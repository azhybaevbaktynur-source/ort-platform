"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { addStaff, changeEnrollmentRole, listPeople, removeEnrollment } from "@/lib/lms/courses";
import { useLmsMe } from "@/lib/lms/useLmsMe";
import { isStaffCourse, type CourseRole, type RosterEntryOut, type StaffPublicOut } from "@/lib/lms/types";
import { useCourse } from "@/components/lms/CourseContext";
import { ToCourseTab } from "@/components/lms/course/ToCourseTab"; // step 3a S2
import { inCourseSpace } from "@/lib/lms/templates"; // step 3a S2
import { ErrorMessage } from "@/components/lms/ErrorMessage";
import { JoinCodeDisplay } from "@/components/lms/JoinCodeDisplay";
import { Disclosure } from "@/components/lms/admin/Disclosure";
import { Pager } from "@/components/lms/Pager";
import { RosterTable } from "@/components/lms/RosterTable";
// --- Phase 6b S5c: staff people tab on the design system ---
import { useListCount } from "@/components/lms/course/StaffCourseUi";
import { Button, ConfirmDialog, EmptyState, Input, LinkButton, LoadingState, PageHeader, STAFF_WIDTH, SearchInput, Select } from "@/components/ui";
// --- Phase 6b S5c end ---
// --- Phase 6 S4b: invite staff without an account ---
import { createCourseStaffInvitation } from "@/lib/lms/invitations";
import { toastInvitationSent } from "@/components/lms/org/InviteDialog";
import { OrgError } from "@/components/lms/org/OrgUi";
// --- Phase 6 S4b end ---
import { AccommodationsSection } from "@/components/lms/accommodations/AccommodationsSection"; // Phase 7a S5
// --- Phase 9 S3: People tabs (Roster · Invitations · Applications), invite students by email ---
import { FileUp, UserPlus } from "lucide-react";
import { useRouter } from "next/navigation";
import { pickLocalized } from "@/lib/lms/localized";
import { PeopleTabs, type PeopleTab } from "@/components/lms/people/PeopleTabs";
import { InviteStudentsDialog } from "@/components/lms/people/InviteStudentsDialog";
import { InvitationList } from "@/components/lms/people/InvitationList";
// --- Phase 9 S3 end ---
// --- Phase 9 S4: People → Applications ---
import { ApplicationsInbox } from "@/components/lms/people/ApplicationsInbox";
import { isExamPrepCourse } from "@/components/lms/exam/ExamSpaceContext"; // D5a
import { listApplications } from "@/lib/lms/applications";
// --- Phase 9 S4 end ---

// S6b: student view
function StaffList({ courseId }: { courseId: string }) {
  const { t } = useTranslation();
  const [items, setItems] = useState<StaffPublicOut[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(async (next?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listPeople(courseId, { cursor: next });
      setItems((p) => (next ? [...p, ...(page.items as StaffPublicOut[])] : (page.items as StaffPublicOut[])));
      setCursor(page.next_cursor);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [courseId]);
  useEffect(() => { void load(); }, [load]);
  return (
    <div>
      <h2 className="mb-3 text-lg font-bold text-slate-900">{t("courses.people.staffTitle")}</h2>
      {error ? <ErrorMessage error={error} onRetry={() => load()} /> : null}
      {loading && items.length === 0 && !error && <p role="status" className="text-sm text-slate-500">{t("lms.common.loading")}</p>}
      {!loading && !error && items.length === 0 && <p className="text-sm text-slate-500">{t("courses.people.empty")}</p>}
      <ul className="divide-y divide-slate-100 rounded-2xl border border-slate-200 bg-white">
        {items.map((s, i) => (
          <li key={i} className="flex items-center justify-between px-4 py-3 text-sm">
            <span className="font-medium text-slate-900">{s.display_name}</span>
            <span className="text-slate-500">{t(`courses.roles.${s.role}`)}</span>
          </li>
        ))}
      </ul>
      <Pager nextCursor={cursor} loading={loading} onMore={() => load(cursor)} />
    </div>
  );
}

/** Step 3a S2 (§3.7, D10): students see the teachers on Обзор; observers and staff keep this page. */
export default function PeoplePage() {
  const { course } = useCourse();
  if (inCourseSpace(course)) return <ToCourseTab courseId={course.id} path="" query={false} />;
  return <PeoplePageBody />;
}

function PeoplePageBody() {
  const { lang, t } = useTranslation();
  const router = useRouter();
  const { course } = useCourse();
  const { me } = useLmsMe();
  const staff = isStaffCourse(course);
  const myRole = course.my_enrollment.role;
  const isTeacher = myRole === "teacher";
  const isOwner = staff && course.is_owner;

  const [role, setRole] = useState("");
  const [state, setState] = useState<"active" | "removed">("active");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<RosterEntryOut[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [removing, setRemoving] = useState<RosterEntryOut | null>(null);
  const [removeError, setRemoveError] = useState<unknown>(null);
  const [email, setEmail] = useState("");
  const [addRole, setAddRole] = useState<"teacher" | "assistant">("assistant");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<unknown>(null);
  // --- Phase 6 S4b: no account with this email -> offer a staff invitation ---
  const [inviteEmail, setInviteEmail] = useState<string | null>(null);
  const [inviting, setInviting] = useState(false);
  const [inviteError, setInviteError] = useState<unknown>(null);
  // --- Phase 6 S4b end ---
  // --- Phase 9 S3 ---
  const [tab, setTab] = useState<PeopleTab>("roster");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [invitationsKey, setInvitationsKey] = useState(0);
  // --- Phase 9 S3 end ---

  const load = useCallback(async (next?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listPeople(course.id, { role: role || undefined, state, q: query || undefined, cursor: next });
      setItems((p) => (next ? [...p, ...(page.items as RosterEntryOut[])] : (page.items as RosterEntryOut[])));
      setCursor(page.next_cursor);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [course.id, role, state, query]);

  useEffect(() => { if (staff) void load(); }, [staff, load]);
  // --- Phase 9 S4: the Applications tab also shows after leaving a form mode while applications exist ---
  const [hasApplications, setHasApplications] = useState(false);
  useEffect(() => {
    if (!staff) return;
    listApplications(course.id, { limit: 1 }).then((p) => setHasApplications(p.items.length > 0)).catch(() => setHasApplications(false));
  }, [staff, course.id]);
  // --- Phase 9 S4 end ---
  const countText = useListCount(); // Phase 6b S5c

  if (!staff) return <StaffList courseId={course.id} />;

  const canManage = isTeacher; // assistants cannot manage the roster (P1-8); the server decides
  const patchItem = (u: RosterEntryOut) => setItems((p) => p.map((x) => (x.enrollment_id === u.enrollment_id ? u : x)));

  const onChangeRole = async (e: RosterEntryOut, r: CourseRole) => {
    setBusyId(e.enrollment_id);
    setError(null);
    try {
      patchItem(await changeEnrollmentRole(course.id, e.enrollment_id, r));
    } catch (err) {
      setError(err);
    } finally {
      setBusyId(null);
    }
  };

  const doRemove = async () => {
    if (!removing) return;
    setBusyId(removing.enrollment_id);
    setRemoveError(null);
    try {
      await removeEnrollment(course.id, removing.enrollment_id);
      setRemoving(null);
      await load();
    } catch (err) {
      setRemoveError(err);
    } finally {
      setBusyId(null);
    }
  };

  const submitAdd = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setAdding(true);
    setAddError(null);
    setInviteEmail(null);
    setInviteError(null);
    try {
      await addStaff(course.id, { email: email.trim(), role: addRole });
      setEmail("");
      await load();
    } catch (err) {
      if ((err as { code?: string }).code === "user_not_found") setInviteEmail(email.trim()); // Phase 6 S4b
      else setAddError(err);
    } finally {
      setAdding(false);
    }
  };

  // --- Phase 6 S4b ---
  const sendInvite = async () => {
    if (!inviteEmail) return;
    setInviting(true);
    setInviteError(null);
    try {
      const inv = await createCourseStaffInvitation(course.id, { email: inviteEmail, role: addRole, language: lang });
      toastInvitationSent(t, inv, inviteEmail);
      setInviteEmail(null);
      setEmail("");
    } catch (err) {
      setInviteError(err);
    } finally {
      setInviting(false);
    }
  };
  // --- Phase 6 S4b end ---

  // --- Phase 9 S3 --- Applications (S4 slot) appear for staff in form enrollment modes only (design 8.1).
  const formMode = course.enrollment_mode === "form_auto" || course.enrollment_mode === "form_review";
  const inviteButton = (
    <Button leftIcon={<UserPlus aria-hidden="true" className="h-4 w-4" />} onClick={() => setInviteOpen(true)}>
      {t("studentInvite.invite")}
    </Button>
  );
  const rosterTab = (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-[auto_auto_minmax(0,1fr)] sm:items-end">
        <Select id="f-role" label={t("courses.people.role")} value={role} onChange={(e) => setRole(e.target.value)}
          options={[
            { value: "", label: t("courses.people.allRoles") },
            { value: "teacher", label: t("courses.roles.teacher") },
            { value: "assistant", label: t("courses.roles.assistant") },
            { value: "student", label: t("courses.roles.student") },
          ]} />
        <Select id="f-state" label={t("courses.people.state")} value={state} onChange={(e) => setState(e.target.value as "active" | "removed")}
          options={[{ value: "active", label: t("courses.people.states.active") }, { value: "removed", label: t("courses.people.states.removed") }]} />
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()); }} className="flex items-end gap-2" role="search">
          <SearchInput id="f-q" value={q} onChange={(v) => { setQ(v); if (!v) setQuery(""); }} containerClassName="min-w-0 flex-1" />
          <Button type="submit" variant="secondary">{t("lms.common.search")}</Button>
        </form>
      </div>

      {error ? <ErrorMessage error={error} onRetry={() => load()} /> : null}
      {loading && items.length === 0 && !error && <LoadingState rows={3} />}
      {!loading && !error && items.length === 0 && <EmptyState mascot="working" title={t("courses.people.empty")} />}
      {items.length > 0 && (
        <RosterTable
          entries={items}
          busyId={busyId}
          countText={countText(items.length, !!cursor)}
          pagination={{ nextCursor: cursor, loading, onLoadMore: () => void load(cursor) }}
          // Owner may manage anyone but the owner; other teachers only students and assistants (P1-8). Never yourself (use leave).
          canChangeRole={(e) => canManage && e.state === "active" && !e.is_owner && e.user.id !== me?.id && (isOwner || e.role !== "teacher")}
          roleOptions={() => (isOwner ? ["teacher", "assistant", "student"] : ["assistant", "student"])}
          canRemove={(e) => canManage && e.state === "active" && !e.is_owner && e.user.id !== me?.id && (isOwner || e.role !== "teacher")}
          onChangeRole={onChangeRole}
          onRemove={(e) => { setRemoveError(null); setRemoving(e); }}
          // D5a: in an exam course a student row opens the student's plan summary
          personHref={isExamPrepCourse(course) ? (e) => (e.role === "student" && e.state === "active"
            ? `/${lang}/courses/${course.id}/people/${e.user.id}?name=${encodeURIComponent(e.user.display_name || e.user.email.split("@")[0])}` : null) : undefined}
        />
      )}

      {canManage && (
        <Disclosure title={t("courses.people.addStaff")}>
        <form onSubmit={submitAdd} noValidate>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-end">
            <Input id="staff-email" type="email" label={t("courses.people.email")} value={email} disabled={adding || inviting}
              onChange={(e) => { setEmail(e.target.value); setInviteEmail(null); }} />
            <Select id="staff-role" label={t("courses.people.role")} value={addRole} disabled={adding || inviting}
              onChange={(e) => setAddRole(e.target.value as "teacher" | "assistant")}
              options={[{ value: "assistant", label: t("courses.roles.assistant") }, ...(isOwner ? [{ value: "teacher", label: t("courses.roles.teacher") }] : [])]} />
            <Button type="submit" variant="secondary" loading={adding} disabled={!email.trim()}>{t("courses.people.add")}</Button>
          </div>
          <ErrorMessage error={addError} className="mt-3" />
          {/* --- Phase 6 S4b --- */}
          {inviteEmail && (
            <div role="status" className="mt-3 space-y-3 rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
              <p>{t("invitations.staff.noAccount", { email: inviteEmail })}</p>
              <Button variant="secondary" loading={inviting} onClick={() => void sendInvite()}>{t("invitations.staff.send")}</Button>
              <p className="text-xs">{t("invitations.staff.sentHint")}</p>
              <OrgError error={inviteError} />
            </div>
          )}
          {/* --- Phase 6 S4b end --- */}
        </form>
        </Disclosure>
      )}

      {/* --- Phase 7a S5: accommodations per student (teacher only, PHASE_7A_DESIGN 4.4) --- */}
      {isTeacher && course.status !== "concluded" && <AccommodationsSection courseId={course.id} />}
      {/* --- Phase 7a S5 end --- */}
    </div>
  );

  return (
    <div className={`space-y-6 w-full ${STAFF_WIDTH.list}`}>
      {/* Phase 6b S5c: PageHeader, add-staff card with design-system fields, roster Table with phone cards (UX T2). */}
      {/* Phase 9 S3: "Invite students" is the page's primary action; the content sits in tabs. */}
      <PageHeader title={t("courseNav.students")} className="mb-2"
        primaryAction={canManage && course.status !== "concluded" ? inviteButton : undefined}
        overflow={course.can_import_roster ? [{ id: "more", items: [{ id: "rosterImport", label: t("rosterImport.title"), icon: <FileUp aria-hidden="true" className="h-4 w-4" /> }] }] : undefined}
        onOverflow={(id) => { if (id === "rosterImport") router.push(`/${lang}/courses/${course.id}/people/roster-import`); }} />
      {/* UX rework D: the join code (it was in the Course page's To do panel). Teachers and assistants; settings for teachers. */}
      {(isTeacher || myRole === "assistant") && !course.my_enrollment.read_only && course.join_code && (
        <section aria-labelledby="people-join-code" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-slate-200 bg-white px-4 py-3">
          <h2 id="people-join-code" className="text-sm font-semibold text-slate-800">{t("courses.settings.joinCode")}</h2>
          <JoinCodeDisplay code={course.join_code} />
          {isTeacher && (
            <Link href={`/${lang}/courses/${course.id}/settings?section=enrollment`} className="inline-flex min-h-11 items-center rounded text-sm font-medium text-brand-700 underline-offset-2 hover:underline sm:min-h-0">
              {t("teaching.manageEnrollment")}
            </Link>
          )}
          {!(course.status === "published" && course.enrollment_mode === "invite_code") && (
            <p className="w-full text-sm leading-6 text-warning-800">
              {course.status === "published" ? t("todo.joinCodeOff") : t("courses.settings.joinCodeInactiveUnpublished")}
            </p>
          )}
        </section>
      )}
      <PeopleTabs
        value={tab}
        onChange={setTab}
        roster={rosterTab}
        invitations={
          <InvitationList courseId={course.id} canManage={canManage} reloadKey={invitationsKey}
            onInvite={course.status !== "concluded" ? () => setInviteOpen(true) : undefined} />
        }
        showInvitations={canManage}
        // --- Phase 9 S4: the applications inbox (form modes, or any application exists) ---
        applications={
          <ApplicationsInbox courseId={course.id} canDecide={canManage} defaultLanguage={course.default_language}
            courseOpen={course.status === "published"} onChanged={() => void load()} />
        }
        showApplications={formMode || hasApplications}
      />
      <InviteStudentsDialog open={inviteOpen} courseId={course.id} courseTitle={pickLocalized(course.title, lang)}
        onClose={() => setInviteOpen(false)}
        onSent={() => setInvitationsKey((k) => k + 1)} />

      <ConfirmDialog open={!!removing} tone="danger" busy={!!busyId} title={t("courses.people.removeTitle")}
        object={removing ? `${removing.user.display_name || removing.user.email} · ${t(`courses.roles.${removing.role}`)}` : undefined}
        effect={t("courses.people.removeBody", { name: removing ? removing.user.display_name || removing.user.email : "" })}
        error={removeError ? <ErrorMessage error={removeError} /> : undefined}
        confirmLabel={t("courses.people.remove")} onConfirm={doRemove} onCancel={() => setRemoving(null)} />
    </div>
  );
}
