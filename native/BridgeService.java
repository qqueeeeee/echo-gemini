package local.geminiecho.bridge;

import android.app.Service;
import android.content.Intent;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.IBinder;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.FileInputStream;
import java.io.IOException;

public final class BridgeService extends Service {
    private static final String TAG = "GeminiEchoBridge";
    private static final String PRIVACY =
        "/sys/devices/soc/10010000.keypad/amz_privacy/state";
    private LocalServerSocket server;
    private LocalSocket client;
    private volatile boolean stopping;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public synchronized int onStartCommand(Intent intent, int flags, int startId) {
        if (server != null) {
            return START_NOT_STICKY;
        }
        String socket = intent == null ? null : intent.getStringExtra("socket");
        if (socket == null || !socket.matches("gemini_echo_[0-9a-f]{32}")) {
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        try {
            server = new LocalServerSocket(socket);
            new Thread(() -> serve(startId), TAG).start();
        } catch (IOException error) {
            Log.e(TAG, "Cannot bind bridge", error);
            stopSelf(startId);
        }
        return START_NOT_STICKY;
    }

    private void serve(int startId) {
        try {
            while (!stopping) {
                LocalSocket connection = server.accept();
                synchronized (this) {
                    if (stopping) {
                        connection.close();
                        return;
                    }
                    client = connection;
                }
                try (LocalSocket active = connection) {
                    int uid = active.getPeerCredentials().getUid();
                    if (uid == Process.ROOT_UID || uid == 2000) {
                        stream(active);
                    }
                } catch (IOException | RuntimeException error) {
                    if (!stopping) {
                        Log.w(TAG, "Audio connection ended", error);
                    }
                } finally {
                    synchronized (this) {
                        client = null;
                    }
                }
            }
        } catch (IOException error) {
            if (!stopping) {
                Log.e(TAG, "Bridge socket closed", error);
            }
        } finally {
            stopSelf(startId);
        }
    }

    private static boolean unmuted() {
        try (FileInputStream privacy = new FileInputStream(PRIVACY)) {
            return privacy.read() == '0';
        } catch (IOException error) {
            return false;
        }
    }

    private void capture(LocalSocket socket, DataOutputStream out, AudioRecord mic) {
        byte[] frame = new byte[640];
        boolean recording = false;
        try {
            while (!stopping && !socket.isClosed()) {
                if (!unmuted()) {
                    if (recording) {
                        mic.stop();
                        recording = false;
                    }
                    SystemClock.sleep(20);
                    continue;
                }
                if (!recording) {
                    mic.startRecording();
                    if (mic.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                        throw new IOException("Microphone failed to start");
                    }
                    recording = true;
                }
                int count = mic.read(frame, 0, frame.length, AudioRecord.READ_BLOCKING);
                if (count < 0) {
                    throw new IOException("Microphone read failed: " + count);
                }
                if (count == frame.length && unmuted()) {
                    synchronized (out) {
                        out.writeByte(1);
                        out.writeInt(count);
                        out.write(frame);
                    }
                }
            }
        } catch (IOException | RuntimeException error) {
            if (!stopping && !socket.isClosed()) {
                Log.w(TAG, "Microphone stream ended", error);
            }
            close(socket);
        } finally {
            mic.release();
        }
    }

    private void stream(LocalSocket socket) throws IOException {
        DataInputStream in = new DataInputStream(socket.getInputStream());
        DataOutputStream out = new DataOutputStream(socket.getOutputStream());
        socket.setSoTimeout(3000);
        int mode = in.readUnsignedByte();
        socket.setSoTimeout(0);
        if (mode < 1 || mode > 3) {
            throw new IOException("Invalid audio mode");
        }
        boolean captureEnabled = (mode & 1) != 0;
        boolean playbackEnabled = (mode & 2) != 0;
        int pcm = AudioFormat.ENCODING_PCM_16BIT;
        int input = AudioFormat.CHANNEL_IN_MONO;
        int output = AudioFormat.CHANNEL_OUT_MONO;
        int inputBuffer = AudioRecord.getMinBufferSize(16000, input, pcm);
        int outputBuffer = AudioTrack.getMinBufferSize(24000, output, pcm);
        if ((captureEnabled && inputBuffer <= 0) || (playbackEnabled && outputBuffer <= 0)) {
            throw new IOException("Audio service does not support the requested PCM formats");
        }
        AudioTrack speaker = playbackEnabled
            ? new AudioTrack(AudioManager.STREAM_MUSIC, 24000, output, pcm,
                Math.max(outputBuffer, 1920), AudioTrack.MODE_STREAM)
            : null;
        Thread capture = null;
        try {
            if (speaker != null && speaker.getState() != AudioTrack.STATE_INITIALIZED) {
                throw new IOException("Speaker initialization failed");
            }
            if (captureEnabled) {
                if (!new java.io.File(PRIVACY).canRead()) {
                    throw new IOException("Privacy latch is unreadable");
                }
                AudioRecord mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,
                    16000, input, pcm, Math.max(inputBuffer, 1280));
                if (mic.getState() != AudioRecord.STATE_INITIALIZED) {
                    mic.release();
                    throw new IOException("Microphone initialization failed");
                }
                capture = new Thread(() -> capture(socket, out, mic), "GeminiEchoCapture");
                capture.start();
            }
            if (speaker == null) {
                in.read();
                return;
            }
            speaker.play();
            byte[] audio = new byte[960];
            while (!stopping) {
                int kind = in.readUnsignedByte();
                int length = in.readInt();
                if (kind == 3 && length == 0) {
                    speaker.pause();
                    speaker.flush();
                    speaker.play();
                    continue;
                }
                if (kind != 2 || length <= 0 || length > audio.length || (length & 1) != 0) {
                    throw new IOException("Invalid speaker frame");
                }
                in.readFully(audio, 0, length);
                int written = speaker.write(audio, 0, length, AudioTrack.WRITE_BLOCKING);
                if (written != length) {
                    throw new IOException("Speaker write failed: " + written);
                }
                synchronized (out) {
                    out.writeByte(4);
                    out.writeInt(0);
                }
            }
        } finally {
            close(socket);
            if (speaker != null) {
                speaker.release();
            }
            if (capture != null) {
                try {
                    capture.join();
                } catch (InterruptedException error) {
                    Thread.currentThread().interrupt();
                }
            }
        }
    }

    private static void close(LocalSocket socket) {
        try {
            socket.close();
        } catch (IOException ignored) {
            // Socket may already be disconnected.
        }
    }

    @Override
    public synchronized void onDestroy() {
        stopping = true;
        if (client != null) {
            close(client);
        }
        if (server != null) {
            try {
                server.close();
            } catch (IOException ignored) {
                // Listener may already be closed.
            }
        }
        super.onDestroy();
    }
}
