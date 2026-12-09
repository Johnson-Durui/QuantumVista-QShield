"""Pydantic v2 request schemas for 量盾 QShield PQC Enterprise REST API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ScanSnippetRequest(BaseModel):
    filename: str = Field(default="edge-gateway.conf", min_length=1, max_length=256)
    language: str | None = Field(default=None, max_length=32)
    content: str = Field(..., max_length=2_000_000)
    persist: bool = True


class ScanWorkspaceRequest(BaseModel):
    target_subdir: str = Field(default="", max_length=256)
    max_files: int = Field(default=120, ge=1, le=500)
    persist: bool = True


class InspectCertRequest(BaseModel):
    pem_text: str = Field(..., max_length=200_000)


class CreateKeyRequest(BaseModel):
    alias: str = Field(..., min_length=1, max_length=128)
    algorithm: str = Field(..., min_length=2, max_length=64)
    purpose: str = Field(default="general", max_length=64)
    description: str = Field(default="", max_length=512)


class KeyActionRequest(BaseModel):
    reason: str = Field(default="", max_length=256)


class EnvelopeEncryptRequest(BaseModel):
    plaintext: str = Field(..., max_length=1_000_000)
    aad: str = Field(default="", max_length=16_384)
    key_id: str | None = Field(default=None, max_length=64)


class EnvelopeBundle(BaseModel):
    x25519_ephemeral_pk_hex: str
    mlkem_ciphertext_b64: str
    nonce_hex: str
    ciphertext_b64: str
    auth_tag_hex: str


class EnvelopeDecryptRequest(BaseModel):
    key_id: str = Field(..., min_length=1, max_length=64)
    key_version: int | None = Field(default=None, ge=1)
    aad: str = Field(default="", max_length=16_384)
    envelope: EnvelopeBundle
    tamper_byte_index: int | None = Field(default=None, ge=0)
    tamper_target: str = Field(default="ciphertext", max_length=32)


class SignMessageRequest(BaseModel):
    message: str = Field(..., max_length=1_000_000)
    key_id: str | None = Field(default=None, max_length=64)
    algorithm: str | None = Field(default=None, max_length=64)


class VerifyMessageRequest(BaseModel):
    message: str = Field(..., max_length=1_000_000)
    signature_b64: str = Field(..., min_length=4, max_length=200_000)
    key_id: str | None = Field(default=None, max_length=64)
    key_version: int | None = Field(default=None, ge=1)
    public_key_hex: str | None = Field(default=None, max_length=200_000)
    algorithm: str | None = Field(default=None, max_length=64)


class TlsHandshakeRequest(BaseModel):
    iterations: int = Field(default=50, ge=5, le=500)
    mtu_bytes: int = Field(default=1500, ge=576, le=9000)


class IssueCertRequest(BaseModel):
    common_name: str = Field(..., min_length=1, max_length=128)
    organization: str = Field(default="QShield Enterprise", max_length=128)
    sans: list[str] = Field(default_factory=list)
    key_algorithm: str = Field(default="ML-DSA-65", max_length=64)
    issuer_cert_id: str | None = Field(default=None, max_length=64)
    validity_days: int = Field(default=365, ge=1, le=3650)


class VerifyChainRequest(BaseModel):
    cert_id: str = Field(..., min_length=1, max_length=64)


class RevokeCertRequest(BaseModel):
    reason: str = Field(default="KEY_COMPROMISE", max_length=64)


class ComplianceAssessRequest(BaseModel):
    data_shelf_life_years: float = Field(default=10.0, ge=0.5, le=50.0)
    migration_years: float = Field(default=3.0, ge=0.5, le=20.0)
    crqc_horizon_years: float = Field(default=10.0, ge=2.0, le=30.0)
    scan_id: str | None = Field(default=None, max_length=64)
    org_sector: str = Field(default="金融与关键信息基础设施", max_length=128)


class BenchmarkSuiteRequest(BaseModel):
    iterations: int = Field(default=100, ge=10, le=2000)
    include_slh_dsa: bool = True


class BitcoinKeygenRequest(BaseModel):
    private_key_hex: str | None = Field(default=None, max_length=128)
    pqc_alg: str = Field(default="ML-DSA-65", min_length=3, max_length=64)


class BitcoinAuditUtxosRequest(BaseModel):
    utxos: list[dict[str, object]] | None = None
    qpu_shor_time_sec: float = Field(default=420.0, ge=1.0, le=604800.0)
    mempool_congestion_multiplier: float = Field(default=1.0, ge=0.1, le=100.0)


class BitcoinHybridMigrateRequest(BaseModel):
    utxo_txid: str = Field(
        default="0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9",
        max_length=128,
    )
    vout: int = Field(default=0, ge=0, le=65535)
    amount_btc: float = Field(default=50.0, gt=0.0, le=21_000_000.0)
    destination_type: str = Field(default="P2QRH-ML-DSA-65", min_length=3, max_length=64)
    tamper_mode: str = Field(default="none", min_length=3, max_length=32)

