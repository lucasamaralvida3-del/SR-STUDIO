#!/bin/bash
# Roda os testes num Android emulado e mostra a arte gerada no log da CI.
set -euo pipefail
app=br.com.srstudio.mobile.debug
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb install -r android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell am instrument -w "$app.test/androidx.test.runner.AndroidJUnitRunner" | tee device.txt
adb logcat -d -s AndroidRuntime:E TestRunner:I | tail -60 || true
adb root >/dev/null; sleep 3; adb wait-for-device
rm -rf device; adb pull "/data/media/0/Android/data/$app/files" device || true
ls -la device || true
if command -v ffmpeg >/dev/null && [[ -f device/oferta.mp4 ]]; then
  ffprobe -v error -show_entries stream=codec_name,pix_fmt,width,height,avg_frame_rate,nb_frames,duration device/oferta.mp4
  ffmpeg -v error -y -ss 2.6 -i device/oferta.mp4 -frames:v 1 device/do-video.jpg
fi
for image in device/*.jpg; do
  [[ -f "$image" ]] || continue
  convert "$image" -resize 540x -quality 78 small.jpg
  base64 -w 4000 small.jpg | sed "s|^|IMG:$(basename "$image" .jpg):|"
done
grep -q "^OK (" device.txt
