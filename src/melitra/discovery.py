"""Local shared Multi discovery. Listing never reads access tokens."""
from dataclasses import dataclass

from . import share
from .events import InputRequired
from .terminal import status
from .ui import prompt


@dataclass(frozen=True)
class InstalledMulti:
    identifier: str
    name: str
    published_template_only: bool = True

    def matches(self, selector):
        return selector == self.name.casefold() or selector == self.identifier or (
            selector.startswith("multi_") and selector == self.multi_id
        )

    @property
    def multi_id(self):
        if self.identifier.startswith(("amp_", "multi_")):
            return self.identifier.replace("amp_", "multi_", 1)
        try:
            value = (share.ROOT / "multi-ids" / self.identifier).read_text().strip()
        except FileNotFoundError:
            return None
        if not share.MULTI_ID.fullmatch(value):
            raise ValueError("Invalid saved Multi ID. Reinstall the shared ZIP.")
        return value

    @property
    def label(self):
        if self.name == self.identifier:
            return self.identifier
        return f"{self.name} ({self.identifier})"


def installed_multis() -> list[InstalledMulti]:
    amps = []
    for path in (share.ROOT / "access").glob("*"):
        if path.name == share.SPONSORED:
            continue
        if not share.ID_PATTERN.fullmatch(path.name) or not path.is_file() or path.is_symlink():
            continue
        try:
            name = share.validate_name((share.ROOT / "amp-names" / path.name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            name = path.name
        amps.append(InstalledMulti(path.name, name))
    return sorted(amps, key=lambda amp: (amp.name.casefold(), amp.identifier))


def select_multi(selector: str | None = None, *, interactive: bool = False) -> InstalledMulti:
    amps = installed_multis()
    if not amps:
        raise InputRequired("No Multis installed. Run melitra use access or melitra use access --plugin FILE.zip.")
    if selector is not None:
        key = selector.strip().casefold()
        for amp in amps:
            if amp.identifier == key:
                return amp
        amps = [amp for amp in amps if amp.matches(key)]
        if not amps:
            raise ValueError("Unknown Multi. Run melitra list to see installed names and IDs.")
    if len(amps) == 1:
        return amps[0]
    if not interactive:
        raise InputRequired("Multiple Multis match. Run melitra list and specify --multi ID.")

    status("Choose a Multi")
    for index, amp in enumerate(amps, 1):
        status(f"  {index}. {amp.label}")
    while True:
        choice = prompt("Enter a number or ID ❯ ").strip()
        for index, amp in enumerate(amps, 1):
            if choice in (str(index), amp.identifier):
                return amp
        status("Choose a number or ID from the list.")


def forget_multi(identifier: str) -> None:
    share.check_id(identifier)
    (share.ROOT / "multi-ids" / identifier).unlink(missing_ok=True)
    (share.ROOT / "amp-names" / identifier).unlink(missing_ok=True)
    share.forget_secret(share.ROOT, share.ROOT / "access" / identifier)


Amp = InstalledMulti
installed_amps = installed_multis
select_amp = select_multi
forget_amp = forget_multi
