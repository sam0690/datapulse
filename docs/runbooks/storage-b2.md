# Attachments in Backblaze B2

Incident attachments go from the browser straight to B2 with a short-lived presigned URL (5 minutes); the API never
carries the bytes. The worker then checks the file (type by content, size, thumbnail, virus scan if ClamAV is on)
before anyone can download it. Download links are presigned too, and expire after 5 minutes.

## One-time setup

1. **Buckets.** In the B2 console create two private buckets, for example `datapulse-attachments-prod` and
   `datapulse-exports-prod` (PDF exports). Keep "Files in bucket are: Private".
2. **Application key.** Application Keys → Add. Restrict it to those two buckets, type "Read and Write". Copy `keyID`
   and `applicationKey` now; B2 shows the key once.
3. **`.env.prod`** (or `.env` when trying B2 from your machine):
   ```
   STORAGE_ENDPOINT_URL=https://s3.<region>.backblazeb2.com     # from the bucket's "Endpoint" field
   STORAGE_ACCESS_KEY_ID=<keyID>
   STORAGE_SECRET_ACCESS_KEY=<applicationKey>
   STORAGE_BUCKET_ATTACHMENTS=datapulse-attachments-prod
   STORAGE_BUCKET_EXPORTS=datapulse-exports-prod
   STORAGE_PUBLIC_ORIGIN=https://<bucket>.s3.<region>.backblazeb2.com    # prod only: lets the page load previews (CSP)
   ```
   The region is read from the endpoint. B2 rejects requests signed for a different region, so use the endpoint as shown.
4. **CORS** (browsers cannot upload without it). Once per bucket:
   - Dev: `make storage-cors ORIGIN=http://localhost:3000`
   - Prod: `make prod-storage-cors` (uses `https://$DOMAIN` from `.env.prod`)
5. **Check it:** `make storage-check` (dev) or `make prod-storage-check`. Each step prints PASS or FAIL with the likely
   cause: server-side write and read, a presigned PUT and GET like the browser makes, and the CORS preflight.

Do not give the key permission to create or delete buckets. At startup the API tries to create missing buckets, fails
quietly with a warning, and carries on; create buckets in the console.

## Sharing a bucket

Set `STORAGE_KEY_PREFIX=datapulse/`. Without it the nightly cleanup deletes every object DataPulse does not know,
including the other application's. CORS (`storage-cors` replaces the rules) and lifecycle settings apply to the whole
bucket, so check what the other application needs before changing them.

## Lifecycle

- In each bucket set **Lifecycle Settings: "Keep only the last version of the file"**. The app never edits objects, and
  deleted attachments should not linger as hidden versions.
- Uploads that were presigned but never completed are deleted by the worker after 24 hours (nightly job).

## When uploads fail

| Symptom | Likely cause |
|---|---|
| "The upload to storage failed" in the browser | CORS not set for the site's origin: `make prod-storage-cors`. Open the browser console: a blocked PUT says so. |
| `storage-check` fails at the first step | Wrong key, bucket name, or key not allowed on that bucket. |
| Server steps pass, presigned PUT fails with 403 | Endpoint region and the signing region differ: set `STORAGE_REGION` to the region in the endpoint. |
| File stays "Checking the file…" | Worker not running or cannot reach storage: see [worker-and-outbox.md](worker-and-outbox.md). With ClamAV on, the first start downloads signatures for a few minutes. |
| Files from before a key change cannot be opened | The new key cannot read the old bucket. Allow the key on the bucket, or move the objects with `rclone`. |

Switching provider (B2 to S3, MinIO, R2) is configuration only: endpoint, region, keys, bucket names.
