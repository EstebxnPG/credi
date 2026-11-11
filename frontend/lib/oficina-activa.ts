"use client";

/**
 * Oficina elegida por el administrador en el selector del navbar.
 *
 * Es solo una preferencia de vista: se envía al backend en el header
 * X-Oficina-Activa y el backend la ignora para cualquier usuario que no sea
 * administrador (las asesoras siempre quedan limitadas a su oficina).
 */

const OFICINA_ACTIVA_KEY = "credi.oficinaActiva";
export const OFICINA_ACTIVA_HEADER = "X-Oficina-Activa";

export function readOficinaActiva(): number | null {
  if (typeof window === "undefined") {
    return null;
  }

  try {
    const value = Number(window.localStorage.getItem(OFICINA_ACTIVA_KEY));
    return Number.isInteger(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

export function writeOficinaActiva(oficinaId: number | null) {
  try {
    if (oficinaId) {
      window.localStorage.setItem(OFICINA_ACTIVA_KEY, String(oficinaId));
    } else {
      window.localStorage.removeItem(OFICINA_ACTIVA_KEY);
    }
  } catch {
    // Sin almacenamiento disponible el administrador ve todas las oficinas.
  }
}
