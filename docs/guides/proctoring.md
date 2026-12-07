# Run an exam and communicate

Open a delivery's **Live progress** tab. Controls appear only for your accepted delivery permissions. A proctor can receive progress/control access without access to students' answers.

## Admission and exam state

**Close entry** stops additional students joining and does not interrupt those already testing. **Open entry** allows joining again, subject to schedule, roster, attempt limits and SEB verification.

**Pause exam** stops the class answering and freezes its ordinary countdown. **Resume exam** lets eligible students continue. A scheduled closing cutoff remains authoritative, including during a pause. Individual pauses are independent of the class pause; resuming the class does not clear an individual pause.

For a unified delivery, check the waiting-room count and choose Start when ready. Starting closes entry and begins the shared clock. Give the class extra time using the Timing controls when authorised. Individual and bulk timing actions are in [student actions](student-actions.md).

## Class announcements

Write in the composer below the scrollable announcement history and choose Send. Each message uses the available history width. Teachers with deletion permission can remove an announcement; it is removed from students' loaded history on the next update. Deleting an announcement does not delete private conversations.

## Student assistance

Use the one-line student picker/search switcher above the private chat. Choosing search expands search; choosing the picker returns to selection. Select a student to see that student's conversation. The response table below has its own independent search.

Read the selected conversation, type in its bottom composer, and send. Resolve raised hands when dealt with. A hand can be raised without sending a message. New student help requests also notify teachers with assistance access in their inbox; retrying the same message does not duplicate that request.

## What students see

The Chat icon opens a draggable, resizable, closable dialog with Announcements and Proctor chat tabs. New messages or announcements open the window and select the relevant tab. Students can close it again. The raised-hand icon sits above Send and turns yellow when active.

## Progress, connection and battery

The live roster includes names/usernames, progress, hand state, contact/save information and supported battery readings. Search the response list to find a student; open Actions for complete authorised information. A contact timestamp is not proof that the device can answer at that moment. Prolonged disconnection and unconfirmed checkpoints generate grouped inbox alerts.

Discharging battery at 20%/10% produces low/critical alerts where the client exposes the Battery Status API. Battery readings are advisory and can be unavailable. The student indicator is hidden when unavailable. Plugging in or recovery above 25% rearms warnings.

## Refresh behavior

Student/proctor status uses one adaptive, incremental stream: normal running checks around eight seconds, paused around five and waiting around ten. Answer saves already carry status/chat updates. Hidden/offline pages suspend applicable requests, failures back off and reconnecting performs a current-state check. Changes are not instantaneous push messages; allow the displayed refresh interval before retrying an action. Explicit actions use request IDs for safe retries.
