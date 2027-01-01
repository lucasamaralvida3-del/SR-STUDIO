package br.com.srstudio.solicitacoes;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONObject;

import java.util.List;

/** De tempos em tempos olha se o PC respondeu ou se chegou lista para pôr preço ou aprovar. Só com os avisos ligados pela pessoa. */
public final class NoticeJob extends JobService {
    private static final int JOB = 2001;
    private static final String CHANNEL = "listas";
    private volatile Thread running;

    private static SharedPreferences prefs(Context context) { return context.getSharedPreferences("sr_notices", Context.MODE_PRIVATE); }

    static boolean on(Context context) { return prefs(context).getBoolean("on", false); }

    static void set(Context context, boolean on) {
        prefs(context).edit().putBoolean("on", on).apply();
        JobScheduler scheduler = (JobScheduler) context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (scheduler == null) return;
        if (!on) { scheduler.cancel(JOB); return; }
        scheduler.schedule(new JobInfo.Builder(JOB, new ComponentName(context, NoticeJob.class)).setPeriodic(15 * 60 * 1000L)
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }

    private static JSONObject seen(Context context) {
        try {
            JSONObject kept = new JSONObject(prefs(context).getString("seen", "{}"));
            return MobileSession.username.equals(kept.optString("user")) ? kept : new JSONObject();  // outra conta começa do zero
        } catch (org.json.JSONException broken) { return new JSONObject(); }
    }

    /** Anota o que a pessoa já está vendo na tela, para não avisar do que ela acabou de olhar. */
    static synchronized List<String> remember(Context context, ListBoard board, List<StudioJob> jobs) {
        try {
            JSONObject seen = seen(context).put("user", MobileSession.username);
            List<String> found = ListBoard.news(board, jobs, seen, MobileSession.can("prices"), MobileSession.can("approve"));
            prefs(context).edit().putString("seen", seen.toString()).apply();
            return found;
        } catch (Exception broken) { return new java.util.ArrayList<>(); }
    }

    @Override public boolean onStartJob(JobParameters params) {
        if (!on(this) || !MobileSession.restore(this)) return false;
        running = new Thread(() -> {
            try {
                PosterApi api = new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", ""));
                List<StudioJob> jobs = StudioJob.parse(api.ask("GET", "/v1/jobs", null));
                ListBoard board = new ListBoard(api.ask("GET", "/v1/jobs/options", null));
                if (!Thread.currentThread().isInterrupted()) {
                    List<String> found = remember(this, board, jobs);
                    boolean flyer = false;  // resposta de encarte abre os encartes; o resto, as listas
                    for (StudioJob job : jobs) flyer |= !job.flyerId.isEmpty() && !found.isEmpty() && found.get(0).startsWith(job.title + ": ");
                    show(this, found, flyer ? StudioActivity.class : ListsActivity.class);
                }
            } catch (Exception offline) { android.util.Log.i("NoticeJob", "Sem resposta agora; tenta na próxima vez."); }
            jobFinished(params, false);
        }, "sr-notices");
        running.start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        Thread thread = running;
        if (thread != null) thread.interrupt();
        return false;
    }

    static void show(Context context, List<String> found, Class<?> screen) {
        if (found.isEmpty()) return;
        NotificationManager manager = (NotificationManager) context.getSystemService(NOTIFICATION_SERVICE);
        if (manager == null) return;
        if (Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Listas e respostas do PC", NotificationManager.IMPORTANCE_DEFAULT));
        PendingIntent open = PendingIntent.getActivity(context, 0, new Intent(context, screen).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        StringBuilder words = new StringBuilder();
        for (String one : found) words.append(words.length() > 0 ? "\n" : "").append(one);
        Notification.Builder note = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(context, CHANNEL) : new Notification.Builder(context);
        manager.notify(JOB, note.setSmallIcon(R.drawable.sr_notice).setColor(PremiumUi.PRIMARY).setContentTitle(found.size() == 1 ? "SR Studio" : "SR Studio: " + found.size() + " novidades")
            .setContentText(found.get(0)).setStyle(new Notification.BigTextStyle().bigText(words.toString())).setContentIntent(open).setAutoCancel(true).build());
    }
}
