param([Parameter(Mandatory)][string]$Serial)
$ErrorActionPreference = 'Stop'
$probe = 'getprop ro.product.device; getprop ro.product.cpu.abi; getprop ro.build.version.release; getprop ro.build.display.id; uname -a; ls -l /dev/snd; cat /proc/asound/cards /proc/asound/pcm; ls /system/bin/tiny*; ls /sys/class/leds; ls -lZ /sys/devices/soc/10010000.keypad/amz_privacy/state; cat /sys/devices/soc/10010000.keypad/amz_privacy/state'
adb -s $Serial shell $probe
if ($LASTEXITCODE) { throw 'Read-only device probe failed.' }
