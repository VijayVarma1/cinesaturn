# Backup and restore

## Automatic protection
- **Before every database upgrade** (a later version with schema changes), Cinesaturn:
  - checks free space;
  - writes a backup to `backups\` and verifies it (integrity check and row counts);
  - applies the upgrade, then validates it (schema version, integrity, no table lost rows).
- **If the upgrade fails**, the verified backup is restored automatically. The failed database is kept beside it,
  never deleted.
- **If the computer stops during an upgrade**, the next start restores the backup first.
- Every upgrade writes a report to `backups\upgrade_reports\`.

## Studio backups (your own)
*Settings → Backups → Back up now* writes a zip of the database, every media file and the Voice Studio data (also
when the voice data folder is on another drive), with a SHA-256 for each file.
*Verify* checks it at any time. Backups stay on this computer in `backups\studio\`. Copy them to another drive or
approved storage yourself.

## Restore
1. Close Cinesaturn.
2. Check the backup first (dry run):
   `& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" restore "<path to backup.zip>"`
3. Restore it:
   `& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" restore "<path to backup.zip>" --apply`
4. Start Cinesaturn. The state you replaced is kept as `database\cineforge_before_restore_<time>.db` and
   `data_before_restore_<time>\`.

## Installing a later version
Run the newer installer over the installed version. Your data and edited settings are kept. Unedited default
settings are refreshed, and the previous copy is kept. To go back, reinstall the earlier version and restore the
automatic pre-upgrade backup (`backups\cineforge_pre_<schema>_<time>.db`) or a studio backup made with it; a version
will not start on a database whose schema is newer than it knows.

## Uninstall
Uninstall removes the program only. To remove your data as well, delete the data folder yourself (the storage
root shown in Settings → Storage locations) after making sure you have the backups you need.
