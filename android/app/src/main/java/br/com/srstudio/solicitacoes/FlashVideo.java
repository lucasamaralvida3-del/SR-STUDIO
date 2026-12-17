package br.com.srstudio.solicitacoes;

import android.graphics.Canvas;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.view.Surface;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;

/** Grava em MP4 o que for desenhado, com o codificador do próprio aparelho. */
final class FlashVideo {
    static final int FPS = 30;

    interface Frame { void draw(Canvas canvas, float seconds); }

    interface Progress { boolean at(int percent); }

    private FlashVideo() { }

    static void write(File target, int width, int height, float seconds, Frame frame, Progress progress) throws Exception {
        MediaFormat format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height);
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        format.setInteger(MediaFormat.KEY_BIT_RATE, 7_000_000);
        format.setInteger(MediaFormat.KEY_FRAME_RATE, FPS);
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);
        MediaCodec codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
        MediaMuxer muxer = null;
        Surface surface = null;
        boolean done = false;
        try {
            codec.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            surface = codec.createInputSurface();
            codec.start();
            muxer = new MediaMuxer(target.getPath(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            int total = Math.round(seconds * FPS);
            Output output = new Output(codec, muxer);
            for (int i = 0; i < total; i++) {
                if (!progress.at(100 * i / total)) throw new InterruptedException();
                Canvas canvas = surface.lockHardwareCanvas();
                try {
                    frame.draw(canvas, i / (float) FPS);
                } finally {
                    surface.unlockCanvasAndPost(canvas);
                }
                output.drain(i + 1, false);
            }
            codec.signalEndOfInputStream();
            output.drain(total, true);
            if (output.written == 0) throw new IOException("O aparelho não gravou o vídeo.");
            muxer.stop();
            done = true;
        } finally {
            try { codec.stop(); } catch (IllegalStateException ignored) { }
            codec.release();
            if (surface != null) surface.release();
            if (muxer != null) try { muxer.release(); } catch (IllegalStateException ignored) { }
            if (!done) target.delete();
        }
    }

    private static final class Output {
        private final MediaCodec codec;
        private final MediaMuxer muxer;
        private final MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        private int track = -1;
        int written;

        Output(MediaCodec codec, MediaMuxer muxer) { this.codec = codec; this.muxer = muxer; }

        /** Retira o que já está pronto; espera quando o codificador fica muito atrás, para não perder quadro. */
        void drain(int sent, boolean last) throws IOException {
            long limit = System.currentTimeMillis() + 10_000;
            while (true) {
                boolean behind = last || sent - written > 3;
                int index = codec.dequeueOutputBuffer(info, behind ? 10_000 : 0);
                if (index == MediaCodec.INFO_TRY_AGAIN_LATER) {
                    if (!last) return;
                    if (System.currentTimeMillis() > limit) throw new IOException("O aparelho demorou demais para gravar o vídeo.");
                } else if (index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    track = muxer.addTrack(codec.getOutputFormat());
                    muxer.start();
                } else if (index >= 0) {
                    ByteBuffer buffer = codec.getOutputBuffer(index);
                    boolean config = (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0;
                    if (buffer != null && info.size > 0 && !config && track >= 0) {
                        // O tempo vem da contagem de quadros: desenhar devagar não deixa o vídeo lento.
                        info.presentationTimeUs = written * 1_000_000L / FPS;
                        muxer.writeSampleData(track, buffer, info);
                        written++;
                    }
                    codec.releaseOutputBuffer(index, false);
                    if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) return;
                }
            }
        }
    }
}
