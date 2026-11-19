"use client";

/**
 * Fila del crédito lista para pegar en el Excel de las asesoras.
 *
 * Orden de columnas (igual al Excel):
 * TIPO CREDITO | FECHA_RAD | No.Lib | APELLIDOS Y NOMBRES DEL CLIENTE | MONTO |
 * MESES | Cedula | TELEFONO | CELULAR | PAGADURIA | COOPERATIVA
 *
 * Las columnas van separadas por tabulador para que Excel reparta cada valor
 * en su celda al pegar.
 */

export type CreditoExcelData = {
  tipo_credito: string | null;
  fecha_registro: string;
  nro_libranza: string | null;
  monto_solicitado: number;
  plazo: number;
  plazo_aprobado?: number | null;
};

export type PensionadoExcelData = {
  nombre_completo: string;
  nombre?: string | null;
  segundo_nombre?: string | null;
  apellidos?: string | null;
  documento: string;
  telefono: string | null;
  celular: string | null;
};

function limpiar(value: string | number | null | undefined) {
  // Un tabulador o salto de línea dentro de un valor correría las columnas.
  return String(value ?? "").replace(/[\t\r\n]+/g, " ").trim();
}

/** Fecha sin hora en formato dd/mm/aaaa, en hora de Colombia. */
export function fechaRadicacion(value: string) {
  const conZonaHoraria = /(Z|[+-]\d{2}:?\d{2})$/.test(value);
  if (!conZonaHoraria) {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : limpiar(value);
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return limpiar(value);
  }
  return new Intl.DateTimeFormat("es-CO", {
    timeZone: "America/Bogota",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(date);
}

/** APELLIDOS NOMBRE SEGUNDO_NOMBRE, en mayúsculas. */
export function apellidosYNombres(pensionado: PensionadoExcelData) {
  const partes = [pensionado.apellidos, pensionado.nombre, pensionado.segundo_nombre]
    .map((parte) => limpiar(parte))
    .filter(Boolean);
  const nombre = partes.length > 0 ? partes.join(" ") : limpiar(pensionado.nombre_completo);
  return nombre.toLocaleUpperCase("es-CO");
}

export function filaExcelCredito(
  credito: CreditoExcelData,
  pensionado: PensionadoExcelData | null,
  pagaduria: string | null | undefined,
  cooperativa: string | null | undefined,
) {
  return [
    credito.tipo_credito,
    fechaRadicacion(credito.fecha_registro),
    credito.nro_libranza,
    pensionado ? apellidosYNombres(pensionado) : "",
    // Número sin puntos ni símbolo para que Excel lo tome como valor.
    Math.round(Number(credito.monto_solicitado) || 0),
    // Plazo vigente (aprobado si existe), igual que la columna MESES del export.
    credito.plazo_aprobado ?? credito.plazo,
    pensionado?.documento,
    pensionado?.telefono,
    pensionado?.celular,
    pagaduria,
    cooperativa,
  ]
    .map(limpiar)
    .join("\t");
}

/**
 * Copia texto al portapapeles. En producción se entra por HTTP (IP de
 * Tailscale), donde el navegador no habilita navigator.clipboard, así que se
 * usa el método clásico como respaldo.
 */
export async function copiarTexto(texto: string) {
  if (typeof navigator !== "undefined" && navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(texto);
      return;
    } catch {
      // Continúa con el respaldo.
    }
  }

  const textarea = document.createElement("textarea");
  textarea.value = texto;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  const ok = document.execCommand("copy");
  document.body.removeChild(textarea);
  if (!ok) {
    throw new Error("No se pudo copiar al portapapeles");
  }
}
