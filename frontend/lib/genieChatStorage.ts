export const USER_ID_KEY = "twiggy_user_id";
const CHAT_STORAGE_PREFIX = "twiggy_genie_chat:";

export function getGenieChatStorageKey(): string | null {
  if (typeof window === "undefined") return null;
  const identity = localStorage.getItem(USER_ID_KEY) || localStorage.getItem("twiggy_token");
  return identity ? `${CHAT_STORAGE_PREFIX}${encodeURIComponent(identity)}` : null;
}

export function clearSavedGenieChat(): void {
  const key = getGenieChatStorageKey();
  if (key) localStorage.removeItem(key);
}
