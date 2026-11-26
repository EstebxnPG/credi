type CreditoConMonto = {
  estado: string;
  monto_solicitado: number;
  monto_aprobado: number | null;
  plazo: number;
  plazo_aprobado?: number | null;
};

// Si el aprobado se aleja tanto del solicitado, probablemente es un error de digitacion
// (por ejemplo 600.000.000 en vez de 6.000.000).
const FACTOR_DESVIO_SOSPECHOSO = 2;

function tieneValoresAprobados(estado: string) {
  const normalizado = estado.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  return normalizado === "aprobado" || normalizado === "finalizado";
}

/**
 * Monto y plazo que deben verse en un listado: los aprobados cuando el credito ya fue
 * aprobado (o finalizo), y los solicitados mientras sigue en tramite.
 */
export function montoParaListado(credito: CreditoConMonto) {
  const solicitado = Number(credito.monto_solicitado);
  const aprobado = credito.monto_aprobado == null ? null : Number(credito.monto_aprobado);
  const esAprobado = tieneValoresAprobados(credito.estado) && aprobado != null;
  const desvioSospechoso =
    esAprobado &&
    solicitado > 0 &&
    (aprobado / solicitado > FACTOR_DESVIO_SOSPECHOSO ||
      solicitado / aprobado > FACTOR_DESVIO_SOSPECHOSO);

  return {
    esAprobado,
    monto: esAprobado ? aprobado : solicitado,
    solicitado,
    plazo: esAprobado ? (credito.plazo_aprobado ?? credito.plazo) : credito.plazo,
    desvioSospechoso,
  };
}
