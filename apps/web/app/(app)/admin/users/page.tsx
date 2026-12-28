"use client";

import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { PasswordDialog } from "@/features/users/components/password-dialog";
import { useUserActions, useUsers } from "@/features/users/hooks";
import { userService } from "@/features/users/service";
import type { Role } from "@/lib/api/types";
import { hasRole, ROLES } from "@/lib/roles";

export default function AdminUsers() {
  const ask = useConfirm();
  const me = useMe();
  const users = useUsers();
  const actions = useUserActions();
  const [msg, setMsg] = React.useState("");
  const [invite, setInvite] = React.useState({ email: "", full_name: "", username: "", role: "monitor" as Role });
  const [created, setCreated] = React.useState<{ email: string; pw: string } | null>(null);

  const setRoles = (id: string, roles: Role[]) =>
    actions.setRoles.mutate({ id, roles }, {
      onSuccess: (r) => setMsg(r.response.ok ? "" : r.response.status === 409 ? "You cannot remove your own admin role." : "Could not change roles."),
    });
  const setActive = (id: string, active: boolean) =>
    actions.setActive.mutate({ id, active }, {
      onSuccess: (r) => setMsg(r.response.ok ? "" : r.response.status === 409 ? "You cannot deactivate yourself." : "Could not update the user."),
    });

  const setUsername = (id: string, username: string) =>
    actions.setUsername.mutate({ id, username }, {
      onSuccess: (r) =>
        setMsg(r.response.ok ? "Roster username saved." : r.response.status === 409 ? "Someone else already has that roster username." : "Could not save the username. It cannot contain an @."),
      onError: () => setMsg("Could not save the username."),
    });

  const closeDialog = React.useCallback(() => setCreated(null), []);

  async function onReset(id: string, email: string) {
    if (!(await ask({ title: `Reset the password of ${email}?`, body: "They are signed out and must use a new one-time password.", action: "Reset password" }))) return;
    setMsg("");
    const r = await userService.resetPassword(id);
    if (r.data) setCreated({ email: r.data.email, pw: r.data.temporary_password });
    else setMsg("Could not reset the password.");
  }

  async function onDelete(id: string, name: string) {
    if (!(await ask({ title: `Delete ${name}?`, body: "This is permanent. It also removes them from all shifts, past ones included.", action: "Delete" }))) return;
    setMsg("");
    const r = await actions.remove(id);
    if (!r.response.ok) setMsg(r.response.status === 409 ? `${name} has history (incidents, tasks, handovers or similar), so they cannot be deleted. Deactivate them instead.` : "Could not delete the user.");
  }

  if (!hasRole(me.roles, "admin")) return <p>This page is for admins.</p>;

  async function onInvite(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    setCreated(null);
    const r = await actions.invite({ email: invite.email, full_name: invite.full_name, username: invite.username, roles: [invite.role] });
    if (r.data) {
      setCreated({ email: r.data.email, pw: r.data.temporary_password });
      setInvite({ email: "", full_name: "", username: "", role: "monitor" });
    } else {
      setMsg(r.response.status === 409 ? "That email or roster username is already registered." : "Write a valid email and a name. A roster username cannot contain an @.");
    }
  }

  return (
    <>
      <h1 className="mb-12 text-4xl">Users</h1>

      <form onSubmit={onInvite} className="mb-12 grid max-w-5xl items-end gap-4 md:grid-cols-2 xl:grid-cols-[repeat(3,minmax(0,1fr))_160px_auto]">
        <Field label="Email" type="email" required value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} />
        <Field label="Full name" required value={invite.full_name} onChange={(e) => setInvite({ ...invite, full_name: e.target.value })} />
        <Field label="Roster username (optional)" autoComplete="off" maxLength={150} value={invite.username} onChange={(e) => setInvite({ ...invite, username: e.target.value })} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="inv-role" className="text-sm font-medium">
            Role
          </label>
          <select
            id="inv-role"
            className="h-12 rounded-sm border border-ink/30 px-3"
            value={invite.role}
            onChange={(e) => setInvite({ ...invite, role: e.target.value as Role })}
          >
            {ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </div>
        <Button type="submit">Add user</Button>
      </form>
      {created && <PasswordDialog key={created.pw} email={created.email} password={created.pw} onClose={closeDialog} />}
      {msg && (
        <p role="status" className="mb-6 text-sm text-sev1">
          {msg}
        </p>
      )}

      <div className="overflow-x-auto border-y border-line">
        <table className="w-full min-w-[960px] text-left text-sm">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="h-10 px-3 font-medium">Name</th>
              <th scope="col" className="px-3 font-medium">Roster username</th>
              <th scope="col" className="px-3 font-medium">Roles</th>
              <th scope="col" className="px-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id} className="border-b border-line align-top last:border-0">
                <td className="px-3 py-3">
                  <div className="font-medium">{u.full_name}</div>
                  <div className="text-muted">{u.email}</div>
                </td>
                <td className="px-3 py-3">
                  <form
                    className="flex items-center gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      setUsername(u.id, String(new FormData(e.currentTarget).get("username")));
                    }}
                  >
                    <input
                      key={u.username}
                      name="username"
                      aria-label={`Roster username of ${u.full_name}`}
                      defaultValue={u.username ?? ""}
                      maxLength={150}
                      autoComplete="off"
                      className="h-9 w-36 rounded-sm border border-ink/30 bg-bg px-2"
                    />
                    <Button size="sm" variant="secondary" type="submit" aria-label={`Save roster username of ${u.full_name}`}>
                      Save
                    </Button>
                  </form>
                </td>
                <td className="px-3 py-3">
                  <fieldset className="flex flex-wrap gap-x-4 gap-y-1">
                    <legend className="sr-only">Roles of {u.full_name}</legend>
                    {ROLES.map((r) => (
                      <label key={r} className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={u.roles.includes(r)}
                          onChange={(e) => {
                            const next = e.target.checked ? [...u.roles, r] : u.roles.filter((x) => x !== r);
                            setRoles(u.id, next as Role[]);
                          }}
                        />
                        {r}
                      </label>
                    ))}
                  </fieldset>
                </td>
                <td className="px-3 py-3">
                  <div className="flex flex-wrap items-center gap-3">
                    {u.is_active ? (
                      <Button size="sm" variant="secondary" onClick={async () => (await ask({ title: `Deactivate ${u.full_name}?`, body: "They are signed out and cannot sign in until reactivated.", action: "Deactivate" })) && setActive(u.id, false)}>
                        Deactivate
                      </Button>
                    ) : (
                      <span className="flex items-center gap-3">
                        <Badge tone="muted">Inactive</Badge>
                        <Button size="sm" variant="secondary" onClick={() => setActive(u.id, true)}>
                          Reactivate
                        </Button>
                      </span>
                    )}
                    {u.id !== me.id && (
                      <Button size="sm" variant="secondary" onClick={() => void onReset(u.id, u.email)}>
                        Reset password
                      </Button>
                    )}
                    {u.id !== me.id && (
                      <Button size="sm" variant="secondary" onClick={() => void onDelete(u.id, u.full_name)}>
                        Delete
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
