#!/bin/sh
# Резервная копия данных сайта (схема guide) из своего Supabase, зашифрованная AES-256.
#
# Запуск из папки проекта:   sh deploy/backup.sh
# По расписанию (cron, каждый день в 03:15):
#   15 3 * * * cd /opt/ulyanovsk-guide && sh deploy/backup.sh >> /var/log/guide-backup.log 2>&1
#
# Пароль шифрования лежит в файле deploy/.backup-pass (права 600, в git не попадает).
# Храните копию пароля отдельно от сервера: без него резервную копию не восстановить.
# Копии храните тоже в России (152-ФЗ).
set -eu

DIR=${BACKUP_DIR:-/var/backups/ulyanovsk-guide}
KEEP_DAYS=${BACKUP_KEEP_DAYS:-14}
PASS_FILE=${BACKUP_PASS_FILE:-deploy/.backup-pass}

[ -s "$PASS_FILE" ] || { echo "Нет файла с паролем $PASS_FILE"; exit 1; }
mkdir -p "$DIR"
chmod 700 "$DIR"

STAMP=$(date +%Y-%m-%d_%H%M)
OUT="$DIR/guide-$STAMP.dump.gpg"

# pg_dump внутри контейнера базы; на диск попадает только зашифрованный поток
docker compose exec -T db pg_dump -U supabase_admin -d postgres -n guide -Fc \
  | gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$PASS_FILE" -o "$OUT"

chmod 600 "$OUT"
[ -s "$OUT" ] || { echo "Пустая резервная копия"; exit 1; }
find "$DIR" -name 'guide-*.dump.gpg' -mtime +"$KEEP_DAYS" -delete
echo "$(date '+%F %T') готово: $OUT ($(du -h "$OUT" | cut -f1))"

# Восстановление (в пустую базу после первого запуска):
#   gpg --batch --decrypt --passphrase-file deploy/.backup-pass guide-ДАТА.dump.gpg \
#     | docker compose exec -T db pg_restore -U supabase_admin -d postgres --clean --if-exists
