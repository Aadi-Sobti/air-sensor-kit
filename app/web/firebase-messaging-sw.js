// Push alerts for the web build while the tab is closed (Firebase Cloud Messaging service worker).
// The file name is fixed by firebase_messaging (https://firebase.google.com/docs/cloud-messaging/flutter/receive).
// The SDK version matches firebase_core_web 4.2.0 (supportedFirebaseJsSdkVersion = '13.3.0').
// The project config lives in firebase-config.js, which is NOT committed (copy firebase-config.js.example; app/README.md).
// The app only registers this worker when the build has push config, so a missing config never affects anyone.
importScripts('https://www.gstatic.com/firebasejs/13.3.0/firebase-app-compat.js');
importScripts('https://www.gstatic.com/firebasejs/13.3.0/firebase-messaging-compat.js');
importScripts('firebase-config.js'); // sets self.FIREBASE_CONFIG

firebase.initializeApp(self.FIREBASE_CONFIG);
firebase.messaging(); // shows the alert's notification (title + body, with the safety line) while the tab is closed
