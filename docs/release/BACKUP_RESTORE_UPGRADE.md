# Backup, restore, upgrade and rollback

## Automatic protection
- **Before every database upgrade** (a new version with schema changes), CineForge:
  - checks free space;
  - writes a backup to `backups\` and verifies it (integrity check and row counts);
  - applies the upgrade, then validates it (schema version, integrity, no table lost rows).
- **If the upgrade fails**, the verified backup is restored automatically. The failed database is kept beside it,
  never deleted.
- **If the computer stops during an upgrade**, the next start restores the backup first.
- Every upgrade writes a report to `backups\upgrade_reports\`.

## Studio backups (your own)
*Settings → Backups → Back up now* writes a zip of the database and every media file, with a SHA-256 for each file.
*Verify* checks it at any time. Backups stay on this computer in `backups\studio\`. Copy them to another drive or
approved storage yourself.

## Restore
1. Close CineForge.
2. Check the backup first (dry run):
   `& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" restore "<path to backup.zip>"`
3. Restore it:
   `& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" restore "<path to backup.zip>" --apply`
4. Start CineForge. The state you replaced is kept as `database\cineforge_before_restore_<time>.db` and
   `data_before_restore_<time>\`.

## Upgrade
Run the new installer over the installed version. Your data and edited settings are kept. Unedited default settings
are refreshed, and the previous copy is kept.

## Rollback to an earlier version
1. Uninstall the current version. Your data is kept.
2. Install the earlier version.
3. If the newer version had upgraded the database schema, restore the automatic pre-upgrade backup
   (`backups\cineforge_pre_<schema>_<time>.db`). Close CineForge and copy it over `database\cineforge.db`, after first
   copying the current file aside, or restore a studio backup made with the earlier version.

An earlier version will not start on a database whose schema is newer than it knows. It refuses rather than guessing.

## Uninstall
Uninstall removes the program only. To remove your data as well, delete the data folder yourself (default
`%LOCALAPPDATA%\CineForgeStudio`) after making sure you have the backups you need.
