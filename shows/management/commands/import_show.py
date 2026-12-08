import json

from django.core.management.base import BaseCommand, CommandError

from shows.importers import ShowImportError, import_show, validate


class Command(BaseCommand):
    help = "Importa (ou atualiza) um reality show a partir de um arquivo JSON."

    def add_arguments(self, parser):
        parser.add_argument("path", help="Arquivo JSON (formato em docs/import_format.md)")
        parser.add_argument("--no-photos", action="store_true", help="Ignorar cover_url e photo_url")
        parser.add_argument("--check", action="store_true", help="Só valida o arquivo, sem gravar nada")

    def handle(self, path, no_photos, check, **options):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as exc:
            raise CommandError(f"Não consegui ler {path}: {exc}")
        if check:
            errors = validate(data)
            if errors:
                raise CommandError("JSON inválido:\n" + "\n".join(errors))
            self.stdout.write(self.style.SUCCESS(
                f"JSON válido: {len(data['participants'])} participantes, {len(data['episodes'])} episódios."
            ))
            return
        try:
            result = import_show(data, with_images=not no_photos)
        except ShowImportError as exc:
            raise CommandError(f"JSON inválido:\n{exc}")
        self.stdout.write(self.style.SUCCESS(result.summary()))
