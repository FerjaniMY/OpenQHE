"""Literature-backed discovery; a catalog entry does not imply executable support.

Families are SDK engineering groups, not a disjoint scientific taxonomy.
See docs/qhe-families.md for assumptions and comparison axes.
"""

from dataclasses import dataclass
from enum import Enum


class ProtocolFamily(str, Enum):
    QOTP = "qotp"
    DEFERRED_TELEPORTATION = "deferred_teleportation"
    CLASSICAL_FHE = "classical_fhe"
    QUANTUM_CODES = "quantum_codes"
    RESTRICTED_MODEL = "restricted_model"
    CONTINUOUS_VARIABLE = "continuous_variable"


class ProtocolStatus(str, Enum):
    SUPPORTED = "supported"
    EXPERIMENTAL = "experimental"
    RESEARCH_ONLY = "research_only"
    NOT_IMPLEMENTED = "not_implemented"


@dataclass(frozen=True, slots=True)
class ProtocolSpec:
    """Immutable public metadata; description concerns the named construction.

    SUPPORTED methods run through QHEContext. EXPERIMENTAL methods are installed
    behind their own interface and await independent review. Paper security
    claims do not establish security of a simulator or of future implementations.
    """

    family: ProtocolFamily
    method: str
    status: ProtocolStatus
    description: str
    references: tuple[str, ...]


_BJ = "https://arxiv.org/abs/1412.8766"
_LIANG = "https://arxiv.org/abs/1812.07107"
_CATALOG = (
    ProtocolSpec(
        ProtocolFamily.QOTP,
        "clifford",
        ProtocolStatus.SUPPORTED,
        "Local QOTP/Clifford statevector simulation with client Pauli-key propagation; "
        "no T gates, authentication, or secure amplitude serialization.",
        (_BJ,),
    ),
    ProtocolSpec(
        ProtocolFamily.DEFERRED_TELEPORTATION,
        "liang_deferred",
        ProtocolStatus.EXPERIMENTAL,
        "Bell-pair/Clifford+T simulation in openqhe.liang with sampled client "
        "measurements and compiled VGT-style key maps; not independently reviewed, "
        "no compactness claim. See docs/protocols/liang-t-gates.md.",
        (_LIANG,),
    ),
    ProtocolSpec(
        ProtocolFamily.DEFERRED_TELEPORTATION,
        "liang_deferred_reference",
        ProtocolStatus.RESEARCH_ONLY,
        "Source-only Bell-pair/Clifford+T reference with exhaustive client branches "
        "and public-circuit replay; not the complete GT/VGT classical layer. "
        "See docs/protocols/liang-t-gates.md and research.liang_reference.",
        (_LIANG,),
    ),
    ProtocolSpec(
        ProtocolFamily.DEFERRED_TELEPORTATION,
        "liang_gt",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Liang GT: quantum-capable client, deferred teleportation and compiled "
        "key functions; paper claims perfect security and quasi-compactness.",
        (_LIANG,),
    ),
    ProtocolSpec(
        ProtocolFamily.DEFERRED_TELEPORTATION,
        "liang_vgt",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Liang VGT: construction-specific key processing with T-count-dependent "
        "decryption; requires quantum client resources.",
        (_LIANG,),
    ),
    ProtocolSpec(
        ProtocolFamily.CLASSICAL_FHE,
        "bj_epr",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Broadbent-Jeffery EPR: quantum-secure classical FHE and deferred corrections; "
        "decryption complexity grows quadratically with T count.",
        (_BJ,),
    ),
    ProtocolSpec(
        ProtocolFamily.CLASSICAL_FHE,
        "bj_aux",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Broadbent-Jeffery AUX: quantum-secure classical FHE and auxiliary states; "
        "evaluation-key polynomial degree grows exponentially with T depth.",
        (_BJ,),
    ),
    ProtocolSpec(
        ProtocolFamily.CLASSICAL_FHE,
        "dss",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Dulek-Schaffner-Speelman: compact polynomial-sized circuit evaluation "
        "using quantum-secure classical leveled FHE and quantum gadgets.",
        ("https://arxiv.org/abs/1603.09717",),
    ),
    ProtocolSpec(
        ProtocolFamily.CLASSICAL_FHE,
        "mahadev",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Mahadev: classical-key leveled QFHE using a suitable quantum-secure "
        "classical HE construction instantiated from LWE.",
        ("https://arxiv.org/abs/1708.02130",),
    ),
    ProtocolSpec(
        ProtocolFamily.CLASSICAL_FHE,
        "brakerski",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Brakerski: classical-key leveled QFHE from LWE; unbounded depth requires "
        "an additional circular-security assumption. Quantum data needs quantum I/O.",
        ("https://doi.org/10.1007/978-3-319-96878-0_3",),
    ),
    ProtocolSpec(
        ProtocolFamily.QUANTUM_CODES,
        "ouyang_tan_fitzsimons",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Quantum-code construction with information-theoretic security for "
        "circuits with a bounded constant number of non-Clifford gates.",
        ("https://arxiv.org/abs/1508.00938",),
    ),
    ProtocolSpec(
        ProtocolFamily.RESTRICTED_MODEL,
        "lai_chung_iqp",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Lai-Chung one-time-pad construction for IQP circuits; restricted "
        "functionality, not generic universal compact QFHE.",
        ("https://doi.org/10.26421/QIC18.9-10-4",),
    ),
    ProtocolSpec(
        ProtocolFamily.RESTRICTED_MODEL,
        "tan_bosonic",
        ProtocolStatus.NOT_IMPLEMENTED,
        "Tan et al. bosonic encoding with commuting computations; hides a "
        "quantified fraction of information, not a blanket perfect-secrecy claim.",
        ("https://doi.org/10.1038/srep33467",),
    ),
    ProtocolSpec(
        ProtocolFamily.CONTINUOUS_VARIABLE,
        "marshall_displacement",
        ProtocolStatus.NOT_IMPLEMENTED,
        "CV displacement encryption: Gaussian demonstrations; cubic-gate "
        "extension is interactive and finite-resource security needs care.",
        ("https://doi.org/10.1038/ncomms13795",),
    ),
)


def _family(value: ProtocolFamily | str) -> ProtocolFamily:
    try:
        return ProtocolFamily(value)
    except (ValueError, TypeError) as exc:
        choices = ", ".join(family.value for family in ProtocolFamily)
        raise ValueError(f"Unknown protocol family {value!r}. Choose from: {choices}.") from exc


def list_protocols(family: ProtocolFamily | str | None = None) -> tuple[ProtocolSpec, ...]:
    """List cataloged methods of every status, optionally by family."""
    if family is None:
        return _CATALOG
    selected = _family(family)
    return tuple(protocol for protocol in _CATALOG if protocol.family == selected)


def get_protocol(family: ProtocolFamily | str, method: str) -> ProtocolSpec:
    """Resolve a case-sensitive pair without claiming the method is executable."""
    selected = _family(family)
    if not isinstance(method, str):
        raise TypeError("method must be a string identifier")
    for protocol in _CATALOG:
        if protocol.method == method:
            if protocol.family != selected:
                raise ValueError(
                    f"Method {method!r} belongs to family {protocol.family.value!r}, "
                    f"not {selected.value!r}."
                )
            return protocol
    choices = ", ".join(protocol.method for protocol in list_protocols(selected))
    raise ValueError(
        f"Unknown method {method!r} for family {selected.value!r}. Choose from: {choices}."
    )
