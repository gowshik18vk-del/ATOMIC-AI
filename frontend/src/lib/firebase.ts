import { getApps, initializeApp } from "firebase/app";
import {
  getAuth,
  getRedirectResult,
  GoogleAuthProvider,
  signInWithPopup,
  signInWithRedirect,
  signOut,
  type UserCredential,
} from "firebase/auth";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "AIzaSyC_3i2im__wh9QMdLmVb3wE39gxTIO16YI",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "atomic-ai-fafdc.firebaseapp.com",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "atomic-ai-fafdc",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "atomic-ai-fafdc.firebasestorage.app",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "565586754985",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "1:565586754985:web:77756f95bc9562107b58b8",
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID || "G-9KJY9TRWQ0",
};

const firebaseApp = getApps().length > 0 ? getApps()[0] : initializeApp(firebaseConfig);
export const firebaseAuth = getAuth(firebaseApp);

const googleProvider = new GoogleAuthProvider();
googleProvider.setCustomParameters({ prompt: "select_account" });

export function formatFirebaseAuthError(err: unknown): string {
  const code = (err as { code?: string })?.code || "";
  const host = typeof window !== "undefined" ? window.location.hostname : "";
  switch (code) {
    case "auth/unauthorized-domain":
      return host === "127.0.0.1"
        ? "127.0.0.1 is not authorized for Google Sign-In. Open http://localhost:8001 instead, or add 127.0.0.1 to Firebase Authorized Domains."
        : `Domain "${host}" is not authorized in Firebase Auth. Add "${host}" under Firebase Console -> Authentication -> Settings -> Authorized domains.`;
    case "auth/operation-not-allowed":
      return "Google Sign-In is not enabled yet in Firebase Console (Authentication -> Sign-in method).";
    case "auth/popup-closed-by-user":
      return "Sign-in popup was closed before completing.";
    case "auth/cancelled-popup-request":
      return "Another sign-in request interrupted the popup. Please try again.";
    default:
      return (err as Error)?.message || "Firebase Google authentication failed.";
  }
}

export async function signInWithGoogleFirebase(): Promise<string | null> {
  try {
    const result: UserCredential = await signInWithPopup(firebaseAuth, googleProvider);
    return await result.user.getIdToken();
  } catch (err) {
    const code = (err as { code?: string })?.code;
    if (code === "auth/popup-blocked") {
      await signInWithRedirect(firebaseAuth, googleProvider);
      return null;
    }
    throw new Error(formatFirebaseAuthError(err));
  }
}

export async function consumeFirebaseRedirectIdToken(): Promise<string | null> {
  try {
    const result = await getRedirectResult(firebaseAuth);
    if (!result?.user) return null;
    return await result.user.getIdToken();
  } catch (err) {
    throw new Error(formatFirebaseAuthError(err));
  }
}

export async function signOutFirebase(): Promise<void> {
  try {
    await signOut(firebaseAuth);
  } catch {
    // ignore sign-out errors if no active Firebase session exists
  }
}
