import { getApps, initializeApp } from "firebase/app";
import {
  createUserWithEmailAndPassword,
  getAuth,
  getRedirectResult,
  GoogleAuthProvider,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
  signOut,
  updateProfile,
  type UserCredential,
} from "firebase/auth";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "AIzaSyCc6pq5o8YlQVmNdLMbxGeOAQY4EaAJCL4",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "atomic-apex.firebaseapp.com",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "atomic-apex",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "atomic-apex.firebasestorage.app",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "516157464167",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "1:516157464167:web:487608edb6740e4c0efec2",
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
      return "This sign-in method is not enabled yet in Firebase Console (Authentication -> Sign-in method).";
    case "auth/popup-closed-by-user":
      return "Sign-in popup was closed before completing.";
    case "auth/cancelled-popup-request":
      return "Another sign-in request interrupted the popup. Please try again.";
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      return "Invalid email or password.";
    case "auth/email-already-in-use":
      return "An account already exists with this email. Switch to Sign In.";
    case "auth/weak-password":
      return "Password must be at least 6 characters.";
    default:
      return (err as Error)?.message || "Firebase authentication failed.";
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

export async function signInWithEmailFirebase(email: string, password: string): Promise<string> {
  try {
    const result = await signInWithEmailAndPassword(firebaseAuth, email, password);
    return await result.user.getIdToken();
  } catch (err) {
    throw new Error(formatFirebaseAuthError(err));
  }
}

export async function signUpWithEmailFirebase(
  email: string,
  password: string,
  displayName?: string
): Promise<string> {
  try {
    const result = await createUserWithEmailAndPassword(firebaseAuth, email, password);
    if (displayName?.trim()) {
      await updateProfile(result.user, { displayName: displayName.trim() });
    }
    return await result.user.getIdToken(true);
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
