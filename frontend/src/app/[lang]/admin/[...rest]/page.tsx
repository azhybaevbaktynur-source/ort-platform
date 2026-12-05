import { notFound } from "next/navigation";

/** Admin fix round #7: an unknown `/{lang}/admin/...` URL renders `admin/not-found.tsx` inside the admin layout, so the
 *  admin navigation stays. */
export default function AdminUnknownPage(): never {
  notFound();
}
