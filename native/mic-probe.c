#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t stopped;

static void stop(int signal_number)
{
    (void)signal_number;
    stopped = 1;
}

static bool unmuted(void)
{
    int fd = open("/sys/devices/soc/10010000.keypad/amz_privacy/state", O_RDONLY);
    if (fd < 0)
        return false;
    char state = 0;
    ssize_t count = read(fd, &state, 1);
    close(fd);
    return count == 1 && state == '0';
}

int main(int argc, char **argv)
{
    bool describe = argc == 2 && strcmp(argv[1], "--describe") == 0;
    bool describe_hfp = argc == 2 && strcmp(argv[1], "--describe-hfp") == 0;
    bool capture_hfp = argc == 2 && strcmp(argv[1], "--capture-hfp") == 0;
    if (argc != 1 && !describe && !describe_hfp && !capture_hfp)
        return 1;
    if (!unmuted()) {
        fprintf(stderr, "Capture blocked by privacy latch\n");
        return 2;
    }
    FILE *pcm = capture_hfp ? fdopen(3, "wb") : stdout;
    if (!pcm) {
        perror("Cannot open PCM output");
        return 1;
    }
    void *library = dlopen("/system/lib/libmixerAPI.so", RTLD_NOW);
    if (!library) {
        fprintf(stderr, "Cannot load mixer: %s\n", dlerror());
        return 1;
    }
    void *(*open_rec)(const char *) = dlsym(library, "MixerOpenRec");
    void *(*get_rec)(void *, int *, unsigned *) = dlsym(library, "MixerGetBufRec");
    int (*release_rec)(void *) = dlsym(library, "MixerReleaseBufRec");
    int (*close_rec)(void *) = dlsym(library, "MixerClose");
    if (!open_rec || !get_rec || !release_rec || !close_rec) {
        fprintf(stderr, "Required mixer symbols are unavailable\n");
        return 1;
    }
    signal(SIGTERM, stop);
    signal(SIGINT, stop);
    signal(SIGPIPE, SIG_IGN);
    // Match the stock descriptor group for this process only.
    if ((describe_hfp || capture_hfp) && setgid(2901) != 0) {
        perror("Cannot set probe group");
        return 1;
    }
    if (!unmuted())
        return 2;
    const char *stream = describe_hfp || capture_hfp ? "micHfp" : "micAsr";
    void *capture = open_rec(stream);
    if (!capture) {
        fprintf(stderr, "Cannot open %s\n", stream);
        return 1;
    }
    if (describe || describe_hfp) {
        fprintf(stderr, "Descriptor probe PID %ld, GID %ld\n",
                (long)getpid(), (long)getegid());
        sleep(2);
        close_rec(capture);
        return 0;
    }

    // Echo Dot Assist reports both capture streams as mono 16 kHz PCM16.
    unsigned char samples[2 * 16000 * 2];
    const unsigned target = sizeof(samples);
    unsigned total = 0;
    struct timespec start, now;
    clock_gettime(CLOCK_MONOTONIC, &start);
    while (total < target && !stopped && unmuted()) {
        clock_gettime(CLOCK_MONOTONIC, &now);
        if (now.tv_sec - start.tv_sec >= 5)
            break;
        int status = 0;
        unsigned count = 0;
        const void *block = get_rec(capture, &status, &count);
        if (!block) {
            fprintf(stderr, "Mixer returned no audio (status %d)\n", status);
            continue;
        }
        if (count > target - total)
            count = target - total;
        count &= ~1u;
        bool permitted = !stopped && unmuted();
        if (permitted)
            memcpy(samples + total, block, count);
        int released = release_rec(capture);
        if (!permitted || released != 0)
            break;
        total += count;
    }
    int closed = close_rec(capture);
    fprintf(stderr, "Read %u of %u PCM bytes; mixer close status %d\n",
            total, target, closed);
    if (total != target || stopped || !unmuted())
        return 1;
    static const char digits[] = "0123456789abcdef";
    char hex[1024];
    if (fputs("GEMINI_ECHO_PCM_BEGIN\n", pcm) < 0)
        return 1;
    for (unsigned offset = 0; offset < target; offset += sizeof(hex) / 2) {
        unsigned count = target - offset;
        if (count > sizeof(hex) / 2)
            count = sizeof(hex) / 2;
        for (unsigned i = 0; i < count; i++) {
            unsigned value = samples[offset + i];
            hex[2 * i] = digits[value >> 4];
            hex[2 * i + 1] = digits[value & 15];
        }
        if (fwrite(hex, 2, count, pcm) != count)
            return 1;
    }
    if (fputs("\nGEMINI_ECHO_PCM_END\n", pcm) < 0 || fflush(pcm) != 0)
        return 1;
    return 0;
}
