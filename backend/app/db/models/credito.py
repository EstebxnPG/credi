from datetime import date, datetime
from sqlalchemy import String, Integer, Numeric, Date, DateTime, ForeignKey, Text, text
from sqlalchemy import func
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
from app.db.mixins import TimestampMixin, SoftDeleteMixin


class Credito(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "creditos"

    id: Mapped[int] = mapped_column(primary_key=True)
    pensionado_id: Mapped[int] = mapped_column(ForeignKey("pensionados.id"), nullable=False)
    asesor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    oficina_id: Mapped[int] = mapped_column(ForeignKey("oficinas.id"), nullable=False)
    cooperativa_id: Mapped[int] = mapped_column(ForeignKey("cooperativas.id"), nullable=False)
    credito_refinanciado_id: Mapped[int | None] = mapped_column(ForeignKey("creditos.id"))
    pagaduria_id: Mapped[int] = mapped_column(ForeignKey("pagadurias.id"), nullable=False)
    nro_libranza: Mapped[str | None] = mapped_column(String(50))
    tipo_credito: Mapped[str | None] = mapped_column(String(50))
    entidad_financiera_origen: Mapped[str | None] = mapped_column(String(150))
    monto_solicitado: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    monto_aprobado: Mapped[float | None] = mapped_column(Numeric(12, 2))
    # plazo = plazo solicitado; plazo_aprobado = el que definio la cooperativa al aprobar.
    plazo: Mapped[int] = mapped_column(Integer, nullable=False)
    plazo_aprobado: Mapped[int | None] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default="Prospecto")
    situacion_credito: Mapped[str] = mapped_column(String(30), nullable=False, default="NORMAL")
    motivo_finalizacion: Mapped[str | None] = mapped_column(String(50))
    fecha_reactivacion: Mapped[date | None] = mapped_column(Date)
    observacion_situacion: Mapped[str | None] = mapped_column(Text)
    valor_cuota: Mapped[float | None] = mapped_column(Numeric(12, 2))
    fecha_desembolso: Mapped[date | None] = mapped_column(Date)
    fecha_fin_estimada: Mapped[date | None] = mapped_column(Date)
    observaciones: Mapped[str | None] = mapped_column(Text)
    tiene_documentos_pendientes: Mapped[bool] = mapped_column(default=False, nullable=False)
    documentos_pendientes: Mapped[str | None] = mapped_column(Text)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    pensionado: Mapped["Pensionado"] = relationship(back_populates="creditos")
    asesor: Mapped["Usuario"] = relationship(back_populates="creditos")
    oficina: Mapped["Oficina"] = relationship(back_populates="creditos")
    cooperativa: Mapped["Cooperativa"] = relationship(back_populates="creditos")
    pagaduria: Mapped["Pagaduria"] = relationship(back_populates="creditos")
    documentos: Mapped[list["Documento"]] = relationship(back_populates="credito")
    pendientes: Mapped[list["PendienteCredito"]] = relationship(back_populates="credito")
    historial: Mapped[list["HistorialCredito"]] = relationship(back_populates="credito")
    refinanciaciones: Mapped[list["Refinanciacion"]] = relationship(back_populates="credito")
    credito_refinanciado: Mapped["Credito | None"] = relationship(remote_side=[id])

    @hybrid_property
    def plazo_vigente(self) -> int:
        """Plazo con el que realmente corre el credito (aprobado si existe, si no el solicitado)."""
        return plazo_vigente_de(self)

    @plazo_vigente.expression
    def plazo_vigente(cls):
        return func.coalesce(cls.plazo_aprobado, cls.plazo)

    @property
    def asesor_nombre(self) -> str | None:
        return self.asesor.nombre if self.asesor else None

    @property
    def pensionado_nombre(self) -> str | None:
        return self.pensionado.nombre_completo if self.pensionado else None

    @property
    def pensionado_documento(self) -> str | None:
        return self.pensionado.documento if self.pensionado else None

    @property
    def pensionado_is_active(self) -> bool | None:
        return self.pensionado.is_active if self.pensionado else None

    @property
    def cooperativa_nombre(self) -> str | None:
        return self.cooperativa.nombre if self.cooperativa else None

    @property
    def pagaduria_nombre(self) -> str | None:
        return self.pagaduria.nombre if self.pagaduria else None


def plazo_vigente_de(credito) -> int:
    """Plazo aprobado si existe; si no, el solicitado. Tolera objetos sin plazo_aprobado."""
    return getattr(credito, "plazo_aprobado", None) or credito.plazo
