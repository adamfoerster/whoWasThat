from django.core.management.base import BaseCommand

from shows.models import PhotoSuggestion


class Command(BaseCommand):
    help = (
        "Resolve as sugestões de foto vencidas (3 dias e pelo menos 4 votos). "
        "As páginas já fazem isso sozinhas; este comando faz na hora."
    )

    def handle(self, **options):
        published, rejected = PhotoSuggestion.objects.resolve_due()
        self.stdout.write(self.style.SUCCESS(f"{published} published, {rejected} rejected"))
