"""Exercise PostgreSQL data recovery without persisting an extra copy of user data."""
from hashlib import sha256
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


class Command(BaseCommand):
    help = "Round-trip application tables through PostgreSQL binary COPY and temporary tables."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("PostgreSQL required")
        tables = {m._meta.db_table: m._meta.pk.column for m in apps.get_models(include_auto_created=True)
                  if m._meta.managed and not m._meta.proxy and m._meta.app_label != "sessions"}
        quote = connection.ops.quote_name
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cursor.execute("SET LOCAL lock_timeout = '2s'")
            cursor.execute("SET LOCAL statement_timeout = '15s'")
            for index, (name, pk) in enumerate(sorted(tables.items())):
                table = quote(name)
                temp = quote(f"recovery_trial_{index}")
                cursor.execute(f"CREATE TEMP TABLE {temp} (LIKE {table}) ON COMMIT DROP")
                def copy_out(source, data=None):
                    digest = sha256()
                    with cursor.copy(f"COPY (SELECT * FROM {source} ORDER BY {quote(pk)}) TO STDOUT (FORMAT binary)") as stream:
                        for chunk in stream:
                            digest.update(chunk)
                            if data is not None:
                                data.extend(chunk)
                                if len(data) > 32 * 1024 * 1024:
                                    raise CommandError("Recovery check size limit exceeded")
                    return digest.digest()
                buffer = bytearray()
                expected = copy_out(table, buffer)
                with cursor.copy(f"COPY pg_temp.{temp} FROM STDIN (FORMAT binary)") as stream:
                    stream.write(buffer)
                del buffer
                if copy_out(f"pg_temp.{temp}") != expected:
                    raise CommandError("Data mismatch")
            transaction.set_rollback(True)
        self.stdout.write(f"PASS recovery drill for {len(tables)} model tables (no persistent backup)")
