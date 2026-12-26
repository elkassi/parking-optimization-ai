"""Mapped footprints in exemples/maroc. Preserve attribution on renamed files."""

from hashlib import sha256

# Display label, filename, OpenStreetMap way, SHA-256 of the distributed DXF.
MOROCCO = (
    (
        "Tanger · Rue d’Angleterre",
        "T01_Rue_Angleterre.dxf",
        307233052,
        "cde4a78fcf8a3babb5f22c15692049b9b1fb4f257ae7d321d10e8517726bedff",
    ),
    (
        "Tanger · Malabata",
        "T02_Malabata.dxf",
        1110427327,
        "93ab8487527afae9da67df87af362e96dbe0e3a9c2409a80bf4e82d74300873c",
    ),
    (
        "Tanger · Zone sportive",
        "T03_Zone_sportive.dxf",
        1326295413,
        "ab5082099cbd87b3f94258bbbd998e94a9f6b37297200e80f8b606b01f60dcbb",
    ),
    (
        "Agadir · Stade Adrar",
        "Agadir_parking_2_OSM.dxf",
        385412451,
        "e4cbc08d71c6b41cb83a85be031577f69fe74aebc005568601e630c298d593bb",
    ),
)
WAYS = {digest: way for _, _, way, digest in MOROCCO}


def attribution(contents: bytes) -> str:
    way = WAYS.get(sha256(contents).hexdigest())
    if not way:
        return ""
    return (
        f"Emprise adaptée, objet {way} · © les contributeurs d’OpenStreetMap "
        "· ODbL 1.0 · https://www.openstreetmap.org/copyright"
    )
