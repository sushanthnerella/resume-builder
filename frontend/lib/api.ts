"use client";
import { AuthenticationDetails, CognitoUser, CognitoUserPool, CognitoUserSession } from "amazon-cognito-identity-js";

type Config = { apiUrl: string; auth: boolean; region?: string; userPoolId?: string; clientId?: string };
let cfg: Config | null = null;

export async function config(): Promise<Config> {
  if (!cfg) cfg = await (await fetch("/config.json", { cache: "no-store" })).json();
  return cfg!;
}

async function pool() {
  const c = await config();
  return new CognitoUserPool({ UserPoolId: c.userPoolId!, ClientId: c.clientId! });
}

export async function token(): Promise<string | null> {
  const c = await config();
  if (!c.auth) return "local";
  const u = (await pool()).getCurrentUser();
  if (!u) return null;
  return new Promise((res) =>
    u.getSession((e: Error | null, s: CognitoUserSession | null) => res(e || !s?.isValid() ? null : s.getIdToken().getJwtToken())),
  );
}

export type LoginResult = "ok" | "new-password";
let pendingUser: CognitoUser | null = null;

export async function login(email: string, password: string): Promise<LoginResult> {
  const user = new CognitoUser({ Username: email, Pool: await pool() });
  return new Promise((res, rej) =>
    user.authenticateUser(new AuthenticationDetails({ Username: email, Password: password }), {
      onSuccess: () => res("ok"),
      onFailure: rej,
      newPasswordRequired: () => { pendingUser = user; res("new-password"); },
    }),
  );
}

export async function setNewPassword(pw: string) {
  return new Promise<void>((res, rej) =>
    pendingUser!.completeNewPasswordChallenge(pw, {}, { onSuccess: () => res(), onFailure: rej }),
  );
}

export async function logout() {
  const c = await config();
  if (c.auth) (await pool()).getCurrentUser()?.signOut();
  location.href = "/login/";
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const c = await config();
  const t = await token();
  if (!t) { location.href = "/login/"; throw new Error("not logged in"); }
  const r = await fetch(c.apiUrl + path, {
    ...init,
    headers: { "content-type": "application/json", ...(c.auth ? { authorization: `Bearer ${t}` } : {}), ...init.headers },
  });
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.json();
}

export async function download(roleId: string, ts: string, name: string) {
  const { url } = await api<{ url: string }>(`/roles/${roleId}/versions/${ts}/files/${name}`);
  window.open(url, "_blank");
}

export async function fileUrl(roleId: string, ts: string, name: string) {
  return (await api<{ url: string }>(`/roles/${roleId}/versions/${ts}/files/${name}`)).url;
}
