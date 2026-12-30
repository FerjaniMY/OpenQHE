from dataclasses import FrozenInstanceError

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import random_statevector

from openqhe import (
    ProtocolFamily,
    ProtocolStatus,
    QHEContext,
    UnsupportedOperationError,
    UnsupportedProtocolError,
    decrypt,
    encrypt,
    evaluate,
    get_protocol,
    list_protocols,
    update_key,
)


@pytest.mark.parametrize("family", ["qotp", ProtocolFamily.QOTP])
def test_context_roundtrip_and_functional_interoperability(family):
    client = QHEContext(family=family, method="clifford")
    server = QHEContext(family=family, method="clifford")
    state = random_statevector(8, seed=42)
    circuit = QuantumCircuit(3)
    circuit.h(0)
    circuit.cx(0, 2)
    circuit.s(2)
    circuit.cz(1, 2)
    circuit.swap(0, 1)
    key = client.keygen(3)
    encrypted = client.encrypt(state, key)
    result = server.evaluate(encrypted, circuit)
    output_key = client.update_key(key, circuit)
    expected = state.evolve(circuit)
    assert client.decrypt(result, output_key).equiv(expected)
    assert decrypt(result, update_key(key, circuit)).equiv(expected)
    assert client.decrypt(evaluate(encrypt(state, key), circuit), output_key).equiv(expected)
    # Public contexts can be independently constructed and never acquire key state.
    assert client == server
    assert client.family is ProtocolFamily.QOTP
    assert client.protocol.status is ProtocolStatus.SUPPORTED
    with pytest.raises(FrozenInstanceError):
        client.method = "dss"


def test_context_preserves_circuit_validation_and_nonmutation():
    ctx = QHEContext(family="qotp", method="clifford")
    state = random_statevector(2, seed=7)
    key = ctx.keygen(1)
    encrypted = ctx.encrypt(state, key)
    before = encrypted.state.data.copy()
    circuit = QuantumCircuit(1)
    circuit.h(0)
    circuit.t(0)
    with pytest.raises(UnsupportedOperationError):
        ctx.evaluate(encrypted, circuit)
    with pytest.raises(UnsupportedOperationError):
        ctx.update_key(key, circuit)
    np.testing.assert_array_equal(encrypted.state.data, before)
    assert ctx.decrypt(encrypted, key).equiv(state)
    with pytest.raises(ValueError, match="exactly 1"):
        ctx.evaluate(encrypted, QuantumCircuit(2))


@pytest.mark.parametrize(
    "protocol",
    [p for p in list_protocols() if p.status is not ProtocolStatus.SUPPORTED],
    ids=lambda p: p.method,
)
def test_unavailable_protocols_never_fall_back_to_clifford(protocol):
    assert get_protocol(protocol.family, protocol.method) is protocol
    message = {
        ProtocolStatus.EXPERIMENTAL: "openqhe.liang",
        ProtocolStatus.RESEARCH_ONLY: "research.liang_reference",
    }.get(protocol.status, "not implemented")
    with pytest.raises(UnsupportedProtocolError, match=message):
        QHEContext(family=protocol.family, method=protocol.method)


@pytest.mark.parametrize("family", ["unknown", "QOTP", "", None, 1, []])
def test_unknown_families_fail_before_execution(family):
    with pytest.raises(ValueError, match="Unknown protocol family"):
        QHEContext(family=family, method="clifford")


def test_wrong_family_unknown_method_and_missing_selection_are_distinct():
    with pytest.raises(ValueError, match="belongs to family 'classical_fhe'"):
        QHEContext(family="qotp", method="dss")
    with pytest.raises(ValueError, match="Unknown method"):
        QHEContext(family="qotp", method="typo")
    with pytest.raises(TypeError, match="method must be a string"):
        QHEContext(family="qotp", method=None)
    with pytest.raises(TypeError):
        QHEContext(family="qotp")


def test_catalog_discovery_and_immutable_records():
    catalog = list_protocols()
    assert len({p.method for p in catalog}) == len(catalog)
    assert {p.family for p in catalog} == set(ProtocolFamily)
    for family in ProtocolFamily:
        assert list_protocols(family.value) == tuple(p for p in catalog if p.family is family)
    assert all(p.description and p.references for p in catalog)
    assert [(p.family, p.method) for p in catalog if p.status is ProtocolStatus.SUPPORTED] == [
        (ProtocolFamily.QOTP, "clifford")
    ]
    with pytest.raises(ValueError, match="Unknown protocol family"):
        list_protocols("typo")
    with pytest.raises(FrozenInstanceError):
        catalog[0].status = ProtocolStatus.NOT_IMPLEMENTED
