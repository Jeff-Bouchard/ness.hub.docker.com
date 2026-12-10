package network.privateness.nesssuite;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

import java.util.Map;

/** Receives only data-only NESS Voice call lifecycle hints. */
public final class IncomingCallMessagingService extends FirebaseMessagingService {
    @Override public void onNewToken(String token) {
        super.onNewToken(token);
        NativePushRegistrar.schedule(getApplicationContext());
    }

    @Override public void onMessageReceived(RemoteMessage message) {
        super.onMessageReceived(message);
        Map<String, String> data = message.getData();
        if (data == null || data.isEmpty()) return;
        String type = data.get("type");
        String callId = data.get("call_id");
        String eventId = data.get("event_id");
        long expiresAt;
        try { expiresAt = Long.parseLong(data.getOrDefault("expires_at", "0")); }
        catch (NumberFormatException ignored) { return; }
        if (callId == null || !callId.matches("^[A-Za-z0-9_-]{20,80}$") ||
            eventId == null || !eventId.matches("^[A-Za-z0-9_-]{16,96}$")) return;
        long now = System.currentTimeMillis() / 1000L;
        if (expiresAt <= now || expiresAt > now + 90L) return;

        if ("call_stopped".equals(type)) {
            NativeCallAlertService.stopCall(getApplicationContext(), callId);
            // "answered" only ends the ringing phase. Any later authoritative
            // server stop reason also releases an active native media lease.
            String reason = data.getOrDefault("reason", "ended");
            if (!"answered".equals(reason)) {
                NativeCallMediaSessionService.stop(getApplicationContext(), callId);
            }
            return;
        }
        if (!"incoming_call".equals(type)) return;
        // FCM may downgrade HIGH to NORMAL. Only the documented high-priority
        // exemption permits starting a foreground service from a background
        // process; the notification remains the fallback if that is unavailable.
        boolean highPriority = message.getPriority() == RemoteMessage.PRIORITY_HIGH;
        NativeCallAlertService.startCall(getApplicationContext(), callId, eventId, expiresAt, highPriority);
    }
}
