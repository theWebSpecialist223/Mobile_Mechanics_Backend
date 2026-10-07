# Mobile Mechanics Backend — Agent Notes

## End-to-end flow checklist

Every flow below is marked **NEEDS ATTENTION**. This means it needs a follow-up before production; it does not mean the whole flow is absent. Keep this checklist aligned with the code when a flow changes.

### Account registration, login, and role routing

- **Current flow:** The mobile app registers a Customer or Mechanic at `/accounts/register/`, logs in at `/api/token/`, stores access and refresh JWTs in Expo SecureStore, fetches `/accounts/me/`, and routes users to customer, mechanic, or admin navigation. The API client refreshes expired access tokens.
- **NEEDS ATTENTION:** Move the Django secret out of source, disable `DEBUG` outside local development, configure HTTPS and production hosts, add authentication throttling, and define account deletion/session revocation behavior. Logout currently clears local JWTs but does not unlink the device push token.
- **Main files:** `accounts/serializers.py`, `accounts/views.py`, `mobilemech/settings.py`, `mmFrontend/mechanic-app/src/context/AuthContext.tsx`, `mmFrontend/mechanic-app/src/navigation/RootNavigator.tsx`.

### Vehicle garage and mileage

- **Current flow:** A customer creates and lists their own vehicles; the API scopes vehicle records to the authenticated owner. The app can submit mileage, and the backend stores a mileage log and updates the vehicle snapshot. Plate numbers have been removed from the model/API/app; migration `vehicles.0005_remove_vehicle_plate_number` drops the database column.
- **NEEDS ATTENTION:** Apply the migration in every environment, remove old database/upload artifacts from source control, assess Git history and backups for previously stored plate values, and decide whether collecting/displaying the VIN is necessary. Add owner-isolation, create, update, delete, and mileage tests.
- **Main files:** `vehicles/models.py`, `vehicles/serializers.py`, `vehicles/views.py`, `vehicles/migrations/0005_remove_vehicle_plate_number.py`, `mmFrontend/mechanic-app/src/api/VehiclesApi.ts`, `mmFrontend/mechanic-app/src/screens/VehiclesScreen.tsx`.

### Customer roadside assistance request

- **Current flow:** The customer selects a garage vehicle, grants location permission, describes the issue, submits a repair job, and follows status in the app. The customer job list and job-detail API are scoped to the signed-in customer or an assigned participant.
- **NEEDS ATTENTION:** Add tests for location denial/unavailable GPS, request ownership, and cross-user job access. Provide a safe retry/error state when vehicle or location loading fails, and decide how customers cancel a request.
- **Main files:** `jobs/views.py`, `jobs/serializers.py`, `jobs/permissions.py`, `mmFrontend/mechanic-app/src/screens/JobsRequestScreen.tsx`, `mmFrontend/mechanic-app/src/screens/JobStatusScreen.tsx`.

### Scheduled service booking

- **Current flow:** The customer chooses a vehicle, service tier, and parts option, then creates a service job.
- **NEEDS ATTENTION:** `VehiclesScreen` currently submits latitude and longitude as `0, 0`. Capture a valid service address/location or make coordinates optional for scheduled jobs before using this flow for dispatch. Clarify that submission is a request, not a confirmed appointment.
- **Main files:** `jobs/models.py`, `jobs/serializers.py`, `mmFrontend/mechanic-app/src/screens/VehiclesScreen.tsx`, `mmFrontend/mechanic-app/src/api/VehiclesApi.ts`.

### Mechanic application and vetting

- **Current flow:** A logged-in applicant uploads identity/insurance documents and application details. Staff review the queue and can approve, reject, or request more information; approval creates a `Mechanic` profile.
- **NEEDS ATTENTION:** The applicant serializer currently allows client writes to review fields such as status and reviewer notes; make these server-managed. The “Update & resubmit” app action reopens a new-application form, but the backend rejects duplicate applications; add an update/resubmission endpoint and prefill prior values. Refresh `/accounts/me/` after an approval so the app leaves the pending screen without requiring a new login. Protect uploaded documents with authenticated/private storage and validate file type and size.
- **Main files:** `mechanics/models.py`, `mechanics/serializers.py`, `mechanics/views.py`, `mechanics/urls.py`, `mmFrontend/mechanic-app/src/api/mechanicApi.ts`, `mmFrontend/mechanic-app/src/screens/MechanicPendingScreen.tsx`, `mmFrontend/mechanic-app/src/screens/MechanicApplicationScreen.tsx`.

### Admin dispatch and mechanic assignment

- **Current flow:** Staff view the active queue, select a mechanic, assign the job, and manage its lifecycle. Staff can also inspect historical jobs and review applications.
- **NEEDS ATTENTION:** Assignment accepts any mechanic record regardless of `is_available` or an existing active job; the mechanic dashboard currently shows a static “Ready for jobs” state. Add an availability control and enforce availability/busy rules server-side. Keep staff-only authorization tests for every admin endpoint.
- **Main files:** `jobs/views.py`, `jobs/serializers.py`, `mechanics/views.py`, `mmFrontend/mechanic-app/src/screens/AdminJobQueueScreen.tsx`, `mmFrontend/mechanic-app/src/screens/AdminAssignScreen.tsx`, `mmFrontend/mechanic-app/src/screens/MechanicDashboardScreen.tsx`.

### Mechanic job, diagnosis, and completion

- **Current flow:** Assigned mechanics view active jobs, mark en route, submit diagnosis and parts estimates, wait for the quote/payment gate, start work, and submit completion notes and parts used.
- **NEEDS ATTENTION:** Add tests for every legal/illegal transition and mechanic ownership. Enforce one active job per mechanic if that is the operating rule, maintain `current_job` consistently, and add in-field inspection/photo capture to the mechanic app rather than relying only on staff-entered findings.
- **Main files:** `jobs/models.py`, `jobs/views.py`, `jobs/serializers.py`, `jobs/urls.py`, `mmFrontend/mechanic-app/src/screens/MechanicDashboardScreen.tsx`, `mmFrontend/mechanic-app/src/api/jobsApi.ts`.

### Quote, payment, and invoice

- **Current flow:** Staff create a quote after diagnosis, the customer submits a payment method/reference, and the backend creates an invoice and marks the job paid.
- **NEEDS ATTENTION:** Payment is not verified by a payment provider; the current endpoint marks any accepted submission as paid. Do not use it for real funds until provider confirmation/webhooks or a staff-confirmed cash process controls the paid state. The quote endpoint also accepts `assigned` and `en_route` jobs, so enforce the diagnosis gate. The invoice endpoint declares participant permissions but does not perform the object-level check; enforce ownership before returning invoice/payment details. Make invoice numbering and payment/job updates atomic and safe under concurrent requests.
- **Main files:** `jobs/views.py`, `jobs/serializers.py`, `payments/models.py`, `mmFrontend/mechanic-app/src/screens/JobStatusScreen.tsx`, `mmFrontend/mechanic-app/src/screens/AdminJobDetailScreen.tsx`.

### Inspection findings and customer reviews

- **Current flow:** A mechanic or staff member records a job finding; the customer can approve or decline additional work. A customer can submit one review after completion, updating the mechanic's rating.
- **NEEDS ATTENTION:** Add authorization and lifecycle tests, prevent decisions from being changed repeatedly after a finding is resolved, validate uploaded image type/size, and make finding photos private. The mobile customer view and staff form exist; direct mechanic-side finding/photo capture remains incomplete.
- **Main files:** `jobs/models.py`, `jobs/serializers.py`, `jobs/views.py`, `mmFrontend/mechanic-app/src/screens/JobStatusScreen.tsx`, `mmFrontend/mechanic-app/src/screens/AdminJobDetailScreen.tsx`.

### Push notification registration and delivery

- **Current flow:** The app obtains an Expo token, registers it for the signed-in user, and the backend/Celery task sends job updates. The app displays foreground notifications and routes notification taps.
- **NEEDS ATTENTION:** Add a token-unregister endpoint and call it on logout/account switch; verify deep links for customer, mechanic, and admin navigators; configure and test the EAS project ID and Android/iOS credentials; add tests for task retries and Expo error responses. The current transport is push notifications, not WebSockets.
- **Main files:** `accounts/models.py`, `accounts/serializers.py`, `accounts/tasks.py`, `accounts/urls.py`, `mmFrontend/mechanic-app/src/context/NotificationContext.tsx`, `mmFrontend/mechanic-app/src/services/notificationService.ts`, `mmFrontend/mechanic-app/src/navigation/navigationRef.ts`.

### Production privacy, deployment, and verification

- **Current flow:** Local development uses SQLite, Redis/Celery for push tasks, and Django's local media directory for uploads.
- **NEEDS ATTENTION:** The current settings use a committed development secret and `DEBUG=True`; the debug media route can serve uploaded identity documents. The SQLite database and uploaded media are tracked in Git. Move secrets to environment configuration, disable debug, configure TLS/secure cookies/hosts, move personal documents and populated databases out of source control, assess repository history/backups for personal data, and define retention/deletion procedures. Move production data to the intended managed database and private file storage.
- **Verification:** The backend currently has only four tests. `manage.py test` passes those four, but does not cover most auth, application, vehicle, payment, privacy, or notification behavior. The mobile TypeScript check currently fails in `RegisterScreen.tsx` because `KeyboardAvoidingView` and `Platform` are used without imports; fix this before release and add repeatable CI checks.

## Notification system

This backend uses Expo push notifications for real customer updates. The app does not rely on Django Channels WebSockets for the current notification flow; instead, it registers device tokens and sends push messages through Celery.

### Current architecture

- Django + DRF powers the API.
- Redis is used for Celery and background job processing.
- Celery sends push delivery work asynchronously.
- Expo push tokens are stored per authenticated user.
- Job lifecycle changes trigger customer notifications.

### Core files

- `accounts/models.py` — `PushToken` model for each registered device token.
- `accounts/serializers.py` — `PushTokenSerializer` to register/update a device token.
- `accounts/urls.py` — `push-tokens/` endpoint.
- `accounts/tasks.py` — `send_push_notification()` Celery task to fan out to all user devices.
- `jobs/views.py` — job assignment and status transition calls that send customer notifications.

### Registration flow

1. The mobile app registers its Expo token after login or app startup.
2. The backend stores it as a `PushToken` tied to the current user.
3. If the token rotates or is reinstalled, the same token record is updated.
4. Dead tokens reported by Expo as `DeviceNotRegistered` are cleaned up automatically.

### Notification dispatch flow

1. A customer job is assigned or a job status advances.
2. The backend view calls `send_push_notification.delay(...)`.
3. Celery picks up the task and reads all push tokens linked to the customer.
4. The task sends a fan-out payload to Expo.
5. Expo delivers the notification to the user’s installed devices.

### Examples in code

- Job assigned: `AssignJobView` calls `send_push_notification.delay(...)`.
- Status update: `AdvanceJobStatusView` sends notifications for `en_route`, `in_progress`, `completed`, and `cancelled`.
- Inspection Finding logged: `JobFindingListCreateView` sends push to customer with finding title, severity, and photo link.
- Inspection Finding decided: `JobFindingDecisionView` sends push to mechanic with customer's approval/decline decision.
- Customer Review submitted: `CreateJobReviewView` recalculates `Mechanic.rating` and notifies mechanic.

### Inspection Findings & Customer Reviews

- `jobs/models.py`:
  - `JobFinding`: tracks supplementary defects/services discovered during active work (`critical`, `recommended`, `advisory`), estimated additional cost, photo attachment, and customer approval state (`pending`, `approved`, `declined`).
  - `JobReview`: stores 1-5 star customer ratings and comment after job completion; automatically recalculates the running average for `Mechanic.rating`.
- `jobs/views.py` & `jobs/urls.py`:
  - `POST /jobs/<uuid:pk>/review/`: customer review submission.
  - `GET / POST /jobs/<uuid:pk>/findings/`: list and create inspection findings.
  - `POST /jobs/<uuid:job_pk>/findings/<uuid:finding_pk>/decide/`: customer approval/decline endpoint.

### Important operational notes

- The notification task is intentionally generic. It accepts `user_id`, `title`, `body`, and optional `data` instead of being tied specifically to jobs.
- This keeps it reusable for future events such as mechanic application outcomes, payment updates, or service reminders.
- WebSocket real-time rooms are still a future enhancement, not the active notification layer.

### Local development

For the notification system to work in development:

1. Start Redis.
2. Start Celery with the project app.
3. Ensure the app registers its Expo token with the backend.
4. Trigger a job update or log an inspection finding to confirm the push is queued and sent.

## Current status

The Expo push path is implemented, but the broader application flows above all need follow-up before production. True in-app live socket delivery, automated dispatch/matching, mechanic live location, and a real payment-provider integration are not complete.
