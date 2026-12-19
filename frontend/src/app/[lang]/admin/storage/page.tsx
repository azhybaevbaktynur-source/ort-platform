import { redirect } from "next/navigation";

/** ADMIN_REVIEW_2026-12 #22: the storage page is folded into Admin → Сервисы (the R2 card holds the totals and the R2
 *  check). Old links and bookmarks keep working. */
export default async function StorageRedirect({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  redirect(`/${lang}/admin/services?tab=providers#storage`);
}
