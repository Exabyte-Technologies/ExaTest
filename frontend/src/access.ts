export type AccessInfo = {
  permissions?: string[];
  owner_name?: string;
  owner_email?: string;
  shared_by?: { name: string; email: string } | null;
  share_id?: string | null;
  can_leave?: boolean;
};
export const can = (resource: AccessInfo, permission: string) =>
  !!resource.permissions?.includes(permission);
export const commandPermission: Record<string, string> = {
  add_time: "add_time",
  remove_time: "remove_time",
  pause: "pause_student",
  resume: "pause_student",
  force_submit: "force_submit",
  save_later: "save_later",
  release_saved: "release_saved",
  revoke_release: "revoke_release",
  replace_code: "replace_code",
  set_untimed: "set_timing",
  set_timed: "set_timing",
  unblock: "unblock",
  retake: "retake",
  trash: "trash",
  restore: "restore",
  reopen: "reopen",
  release_result: "release_result",
};
export function togglePermission(
  values: string[],
  permission: string,
  checked: boolean,
  prerequisites: Record<string, string[]>,
  base: string,
) {
  const result = new Set(values);
  if (checked) {
    result.add(permission);
    (prerequisites[permission] || []).forEach((p) => result.add(p));
  } else {
    result.delete(permission);
    Object.entries(prerequisites).forEach(([key, dependencies]) => {
      if (dependencies.includes(permission)) result.delete(key);
    });
  }
  result.add(base);
  return [...result].sort();
}
