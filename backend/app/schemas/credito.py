from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional
from datetime import date, datetime

# Limites que impone la base de datos: Numeric(12, 2) y columnas de texto acotadas.
# Validarlos aqui evita errores 500 y deja un mensaje claro.
MONTO_MAXIMO = 9_999_999_999.99
PLAZO_MAXIMO = 600

Monto = Field(default=None, le=MONTO_MAXIMO)
Plazo = Field(default=None, le=PLAZO_MAXIMO)

# Estados válidos definidos en el SRS
ESTADOS_VALIDOS = {
    "Prospecto",
    "Enviado a cooperativa",
    "Devuelto por corrección",
    "Reenviado",
    "Visado",
    "Aprobado",
    "Rechazado",
    "Finalizado",
}

TIPOS_CREDITO_VALIDOS = {
    "NUEVO",
    "REFINANCIACION",
    "COMPRA CARTERA",
}

MOTIVOS_FINALIZACION_VALIDOS = {
    "PAGO_NORMAL",
    "REFINANCIADO",
    "COMPRA_CARTERA_INTERNA",
    "COMPRA_CARTERA_EXTERNA",
    "AJUSTE_MIGRACION",
    "ANULADO",
    "OTRO",
}

SITUACIONES_CREDITO_VALIDAS = {
    "NORMAL",
    "PENDIENTE_CIERRE",
    "ACTIVO_INCONSISTENTE",
    "CIERRE_VALIDADO",
}


def normalizar_tipo_credito(value: str | None) -> str | None:
    if value is None:
        return None

    normalized = " ".join(value.strip().upper().split())
    if not normalized:
        return None

    aliases = {
        "NUEVO": "NUEVO",
        "NUEVA": "NUEVO",
        "PLAN PRIMA": "NUEVO",
        "CAMBIO": "NUEVO",
        "REF": "REFINANCIACION",
        "REFINANCIACION": "REFINANCIACION",
        "REFINANCIACIÓN": "REFINANCIACION",
        "COMPRA": "COMPRA CARTERA",
        "COMPRA CARTERA": "COMPRA CARTERA",
        "COMPRA DE CARTERA": "COMPRA CARTERA",
    }
    if normalized in aliases:
        return aliases[normalized]
    if normalized.startswith("REF"):
        return "REFINANCIACION"
    if "COMPRA" in normalized or "CARTERA" in normalized:
        return "COMPRA CARTERA"
    return normalized

# Transiciones permitidas: desde → {hacia donde puede ir}
TRANSICIONES_VALIDAS: dict[str, set[str]] = {
    "Prospecto":              {"Enviado a cooperativa", "Visado"},
    "Enviado a cooperativa":  {"Visado", "Devuelto por corrección", "Aprobado", "Rechazado"},
    "Devuelto por corrección":{"Reenviado", "Visado"},
    "Reenviado":              {"Visado", "Devuelto por corrección", "Aprobado", "Rechazado"},
    # Visado: la cooperativa esta visando el credito, paso previo a la decision.
    "Visado":                 {"Devuelto por corrección", "Aprobado", "Rechazado"},
    "Aprobado":               {"Finalizado"},
    "Rechazado":              set(),   # estado final
    "Finalizado":             {"Aprobado"},   # correccion controlada de cierre
}


# ─── Create ──────────────────────────────────────────────────────────────────
class CreditoCreate(BaseModel):
    pensionado_id: int
    asesor_id: int
    oficina_id: int
    cooperativa_id: int
    credito_refinanciado_id: Optional[int] = None
    pagaduria_id: int
    monto_solicitado: float = Field(le=MONTO_MAXIMO)
    plazo: int = Field(le=PLAZO_MAXIMO)
    nro_libranza: Optional[str] = Field(default=None, max_length=50)
    tipo_credito: str = "NUEVO"
    entidad_financiera_origen: Optional[str] = Field(default=None, max_length=150)
    observaciones: Optional[str] = None
    tiene_documentos_pendientes: bool = False
    documentos_pendientes: Optional[str] = None

    @field_validator("monto_solicitado")
    @classmethod
    def monto_positivo(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("El monto solicitado debe ser mayor a 0")
        return v

    @field_validator("plazo")
    @classmethod
    def plazo_positivo(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("El plazo debe ser mayor a 0")
        return v

    @field_validator("tipo_credito")
    @classmethod
    def tipo_credito_valido(cls, v: str) -> str:
        v = normalizar_tipo_credito(v)
        if v not in TIPOS_CREDITO_VALIDOS:
            raise ValueError("Tipo de credito debe ser NUEVO, REFINANCIACION o COMPRA CARTERA")
        return v

    @field_validator("entidad_financiera_origen")
    @classmethod
    def entidad_origen_limpia(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


# ─── Update (campos editables por asesora) ───────────────────────────────────
class CreditoUpdate(BaseModel):
    """
    El servicio valida cuales campos son modificables segun el estado del credito.
    """
    monto_solicitado: Optional[float] = Monto
    monto_aprobado: Optional[float] = Monto
    plazo: Optional[int] = Plazo
    plazo_aprobado: Optional[int] = Plazo
    valor_cuota: Optional[float] = Monto
    nro_libranza: Optional[str] = Field(default=None, max_length=50)
    tipo_credito: Optional[str] = None
    motivo_finalizacion: Optional[str] = None
    entidad_financiera_origen: Optional[str] = Field(default=None, max_length=150)
    observaciones: Optional[str] = None
    pagaduria_id: Optional[int] = None
    cooperativa_id: Optional[int] = None
    credito_refinanciado_id: Optional[int] = None
    tiene_documentos_pendientes: Optional[bool] = None
    documentos_pendientes: Optional[str] = None

    @field_validator("monto_solicitado")
    @classmethod
    def monto_positivo(cls, v):
        if v is not None and v <= 0:
            raise ValueError("El monto solicitado debe ser mayor a 0")
        return v

    @field_validator("monto_aprobado")
    @classmethod
    def monto_aprobado_positivo(cls, v):
        if v is not None and v <= 0:
            raise ValueError("El monto aprobado debe ser mayor a 0")
        return v

    @field_validator("valor_cuota")
    @classmethod
    def valor_cuota_no_negativo(cls, v):
        if v is not None and v < 0:
            raise ValueError("El valor de la cuota no puede ser negativo")
        return v

    @field_validator("plazo", "plazo_aprobado")
    @classmethod
    def plazo_positivo(cls, v):
        if v is not None and v <= 0:
            raise ValueError("El plazo debe ser mayor a 0")
        return v

    @field_validator("tipo_credito")
    @classmethod
    def tipo_credito_valido(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = normalizar_tipo_credito(v)
        if v not in TIPOS_CREDITO_VALIDOS:
            raise ValueError("Tipo de credito debe ser NUEVO, REFINANCIACION o COMPRA CARTERA")
        return v

    @field_validator("entidad_financiera_origen")
    @classmethod
    def entidad_origen_limpia(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("motivo_finalizacion")
    @classmethod
    def motivo_finalizacion_limpio(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().upper()
        if not v:
            return None
        if v not in MOTIVOS_FINALIZACION_VALIDOS:
            raise ValueError(
                "motivo_finalizacion debe ser PAGO_NORMAL, REFINANCIADO, "
                "COMPRA_CARTERA_INTERNA, COMPRA_CARTERA_EXTERNA, "
                "AJUSTE_MIGRACION, ANULADO u OTRO"
            )
        return v


class CreditoObservacionesUpdate(BaseModel):
    observaciones: Optional[str] = None

    @field_validator("observaciones")
    @classmethod
    def observaciones_limpias(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


# ─── Cambio de estado ────────────────────────────────────────────────────────
class CreditoCerrarManual(BaseModel):
    observaciones: Optional[str] = None
    motivo_finalizacion: str = "PAGO_NORMAL"

    @field_validator("motivo_finalizacion")
    @classmethod
    def motivo_finalizacion_valido(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in MOTIVOS_FINALIZACION_VALIDOS:
            raise ValueError(
                "motivo_finalizacion debe ser PAGO_NORMAL, REFINANCIADO, "
                "COMPRA_CARTERA_INTERNA, COMPRA_CARTERA_EXTERNA, "
                "AJUSTE_MIGRACION, ANULADO u OTRO"
            )
        return v

    @field_validator("observaciones")
    @classmethod
    def observaciones_limpias(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class CreditoMarcarInconsistente(BaseModel):
    fecha_reactivacion: date
    observacion_situacion: str

    @field_validator("observacion_situacion")
    @classmethod
    def observacion_requerida(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("observacion_situacion es obligatoria")
        return v


class CreditoResolverSituacion(BaseModel):
    observaciones: Optional[str] = None

    @field_validator("observaciones")
    @classmethod
    def observaciones_limpias(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class CreditoCambioEstado(BaseModel):
    """
    Endpoint dedicado para cambiar el estado de un crédito.
    Al aprobar, monto_aprobado es obligatorio.
    """
    estado_nuevo: str
    observaciones: Optional[str] = None
    motivo_finalizacion: Optional[str] = None

    # Campos solo relevantes al aprobar
    monto_aprobado: Optional[float] = Monto
    plazo_aprobado: Optional[int] = Plazo
    valor_cuota: Optional[float] = Monto
    fecha_desembolso: Optional[date] = None
    fecha_fin_estimada: Optional[date] = None

    @field_validator("estado_nuevo")
    @classmethod
    def estado_valido(cls, v: str) -> str:
        if v not in ESTADOS_VALIDOS:
            raise ValueError(
                f"Estado '{v}' no válido. Opciones: {', '.join(sorted(ESTADOS_VALIDOS))}"
            )
        return v

    @model_validator(mode="after")
    def monto_requerido_si_aprobado(self):
        if self.estado_nuevo == "Aprobado":
            if not self.monto_aprobado:
                raise ValueError("monto_aprobado es obligatorio cuando el estado es Aprobado")
            if (
                self.fecha_desembolso
                and self.fecha_fin_estimada
                and self.fecha_fin_estimada <= self.fecha_desembolso
            ):
                raise ValueError("fecha_fin_estimada debe ser posterior a fecha_desembolso")
        if self.estado_nuevo == "Finalizado":
            if not self.motivo_finalizacion:
                raise ValueError("motivo_finalizacion es obligatorio cuando el estado es Finalizado")
            self.motivo_finalizacion = self.motivo_finalizacion.strip().upper()
            if self.motivo_finalizacion not in MOTIVOS_FINALIZACION_VALIDOS:
                raise ValueError(
                    "motivo_finalizacion debe ser PAGO_NORMAL, REFINANCIADO, "
                    "COMPRA_CARTERA_INTERNA, COMPRA_CARTERA_EXTERNA, "
                    "AJUSTE_MIGRACION, ANULADO u OTRO"
                )
        if self.monto_aprobado is not None and self.monto_aprobado <= 0:
            raise ValueError("monto_aprobado debe ser mayor a 0")
        if self.plazo_aprobado is not None and self.plazo_aprobado <= 0:
            raise ValueError("plazo_aprobado debe ser mayor a 0")
        return self


# ─── Read ────────────────────────────────────────────────────────────────────
class CreditoRead(BaseModel):
    id: int
    pensionado_id: int
    pensionado_nombre: Optional[str] = None
    pensionado_documento: Optional[str] = None
    pensionado_is_active: Optional[bool] = None
    asesor_id: int
    asesor_nombre: Optional[str] = None
    oficina_id: int
    cooperativa_id: int
    cooperativa_nombre: Optional[str] = None
    credito_refinanciado_id: Optional[int]
    pagaduria_id: int
    pagaduria_nombre: Optional[str] = None
    nro_libranza: Optional[str]
    tipo_credito: Optional[str]
    entidad_financiera_origen: Optional[str]
    monto_solicitado: float
    monto_aprobado: Optional[float]
    plazo: int
    plazo_aprobado: Optional[int] = None
    plazo_vigente: Optional[int] = None
    estado: str
    situacion_credito: str = "NORMAL"
    motivo_finalizacion: Optional[str]
    fecha_reactivacion: Optional[date]
    observacion_situacion: Optional[str]
    valor_cuota: Optional[float]
    fecha_desembolso: Optional[date]
    fecha_fin_estimada: Optional[date]
    observaciones: Optional[str]
    tiene_documentos_pendientes: bool
    documentos_pendientes: Optional[str]
    fecha_registro: datetime
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
