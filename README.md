# MY-FPL-DATA — FPL Vortex graphics

The repository refreshes every 30 minutes (:07 and :37 UTC, GitHub Actions best-effort). It preserves the original canonical model, original graphics and all 13 report types. The native refresh workflow generates PNGs and exact 277–280-character X-ready captions (including hashtags), not a new Excel workbook or Google Sheet/Drive output. Existing historical files are retained. The separate hosted analytics launcher is not changed by this migration.

## Authorization and recovery runbook

1. In this repository's Settings → Secrets and variables → Actions, set either `GOOGLE_DRIVE_OAUTH_JSON` (authorized-user JSON with client_id, client_secret, refresh_token, token_uri) or all three `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN`. Use the existing authorized-user grant with access to the original model inputs; the current client requests the Google Drive scope and restores inputs read-only. No Google Sheets scope is required for the native graphics workflow.
2. Set `TELEGRAM_BOT_TOKEN` (the existing authorized bot token) and `TELEGRAM_CHAT_ID` (the intended chat/channel ID; bot must be permitted to post). Do not share these values in logs, issues or messages.
3. Run **Verify private graphics authorization (read only)**. It reports only credential presence, OAuth read access, bot identity and chat read access, never secret values and never sends a message.
4. Verify the approved destination and coordinate delivery with the existing Telegram publishing queue before enabling both senders to the same chat. The local 45-minute interval is not a shared cross-repository cooldown. Review a fresh **Refresh FPL Vortex graphics** run: inspect the generated PNG and caption artifact and require a confirmed Telegram message ID in `output/telegram_graphics_receipts.json`. A successful code-validation-only push is not proof of a live send.
5. If a send is recorded as attempted without a message ID, reconcile the Telegram history before replaying. Never remove the receipt or blindly retry an uncertain upload. Resolve the underlying source/credential failure before rerunning; never publish old archived graphics.

The original model source remains pinned to commit `ecb350834cabb593ef134288659590aec6837160`, blob `c9071482f7e87865dd7b61512b34fcdf3b8f891d`. The strict model, official/elite data freshness, forecast identity and caption checks remain in force. No X posting is performed.
