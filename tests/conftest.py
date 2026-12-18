import numpy as np
import pytest

from subsurface.localization.synth import SynthConfig, generate


@pytest.fixture(scope="session")
def clean_case():
    """Very high SNR synthetic case with known ground truth."""
    cfg = SynthConfig(source_m=(3.0, -2.0, -5.0), snr_db=60.0, seed=1)
    rec, truth = generate(cfg)
    return rec, truth


@pytest.fixture
def rng():
    return np.random.default_rng(1234)


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch):
    """Offline guard (HG-1): any attempt to connect to a non-loopback address fails the test."""
    import ipaddress
    import socket

    real_connect = socket.socket.connect

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else address
        try:
            ok = ipaddress.ip_address(host).is_loopback
        except ValueError:
            ok = host in ("localhost", "testserver")
        if not ok:
            raise AssertionError(f"outbound network connection attempted to {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
