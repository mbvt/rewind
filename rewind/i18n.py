"""Request-local language selection for generated interface text, never imported values."""
from contextlib import contextmanager
from contextvars import ContextVar

language = ContextVar("rewind_language", default="fr")

def is_en():
    return language.get() == "en"

def tr(fr, en):
    return en if is_en() else fr

@contextmanager
def localize(lang):
    token = language.set("en" if lang == "en" else "fr")
    try:
        yield
    finally:
        language.reset(token)


def import_note(note):
    """Translate only the application's own stored importer explanations.

    Persisted French notes predate the language selector. Match structured
    templates exactly; neither filenames nor values from exports are changed.
    """
    if not is_en() or not note:
        return note
    import re
    exact = {
        "couverture déduite des dates des opérations":"coverage inferred from transaction dates",
        "couverture : bornes du nom de fichier, plafonnées à la date de l'export":"coverage: filename date bounds capped at the export date",
        "une ligne par heure de lecture, sans durée":"one row per playback hour, without duration",
        "durées lues dans « Seconds Viewed »":"durations read from “Seconds Viewed”",
        "heures supposées en UTC dans l'export":"export times assumed to be UTC",
        "historique clairsemé : impossible de distinguer 'pas regardé' de 'non enregistré'":"sparse history: cannot distinguish not watched from not recorded",
        "achats numériques non lus":"digital purchases not read",
        "une ligne par article":"one row per item",
    }
    patterns = [
        (r"(\d+) profil\(s\) lu\(s\), tous gardés","{} profiles read, all retained"),
        (r"le choix des profils s'applique à l'affichage","profile selection applies to display"),
        (r"date seule \(ordre (.+)\), sans profil ni durée","date only (order {}), no profile or duration"),
        (r"fin ramenée à (\d{4}-\d{2}-\d{2}) \(dernière opération le (\d{4}-\d{2}-\d{2}) \+ (\d+) jours\)","end reduced to {} (last transaction on {} + {} days)"),
        (r"début ramené au (\d{4}-\d{2}-\d{2}) \(aucune opération avant\)","start reduced to {} (no earlier transaction)"),
        (r"(\d+) lignes écartées \(bandes-annonces, moins d'une minute\)","{} rows excluded (trailers, under one minute)"),
        (r"(\d+) lignes de commandes annulées écartées","{} cancelled order rows excluded"),
    ]
    def part(value):
        value = value.strip()
        if value in exact:
            return exact[value]
        for pattern, result in patterns:
            m = re.fullmatch(pattern, value)
            if m:
                return result.format(*m.groups())
        return value
    return " ; ".join(part(value) for value in note.split(";"))
