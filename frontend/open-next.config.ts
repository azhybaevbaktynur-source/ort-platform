// OpenNext adapter for Cloudflare Workers (docs/runbooks/CLOUDFLARE_WORKERS.md); `next dev` and `next start` ignore it.
// The app has no ISR, no revalidation and no Server Actions, so prerendered pages are read from the Workers static
// assets (read-only cache, no R2/KV bucket to create or pay for).
import { defineCloudflareConfig } from "@opennextjs/cloudflare";
import staticAssetsIncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/static-assets-incremental-cache";

export default defineCloudflareConfig({
  incrementalCache: staticAssetsIncrementalCache,
});
