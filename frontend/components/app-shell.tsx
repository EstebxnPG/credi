"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";
import { navItems, navSections } from "@/lib/navigation";
import { readOficinaActiva, writeOficinaActiva } from "@/lib/oficina-activa";
import { clearSession, readSession } from "@/lib/session";

type Oficina = {
  id: number;
  nombre: string;
  color?: string;
};

const officeDotClasses: Record<string, string> = {
  blue: "bg-blue-600",
  red: "bg-red-600",
  teal: "bg-teal-600",
  amber: "bg-amber-500",
  stone: "bg-stone-500",
};

const officeBoxClasses: Record<string, string> = {
  blue: "border-blue-700/30 bg-blue-50",
  red: "border-red-500/30 bg-red-50",
  teal: "border-teal-700/30 bg-teal-50",
  amber: "border-amber-700/30 bg-amber-50",
  stone: "border-stone-800/20 bg-stone-100",
};

type Notificacion = {
  id: number;
  titulo: string;
  mensaje: string;
  href: string;
  leida: boolean;
};

type NotificationPage = {
  items: Notificacion[];
  total: number;
  unread: number;
};

export function AppShell({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const pathname = usePathname();
  const router = useRouter();
  const session = readSession();
  const [notifications, setNotifications] = useState<Notificacion[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [bellOpen, setBellOpen] = useState(false);
  const [toast, setToast] = useState<Notificacion | null>(null);
  const knownIds = useRef<Set<number> | null>(null);
  const isAdmin = session?.rol === "administrador";
  const [oficinas, setOficinas] = useState<Oficina[]>([]);
  const [oficinaActiva, setOficinaActiva] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    setOficinaActiva(isAdmin ? readOficinaActiva() : null);

    apiFetch<Oficina[]>("/api/v1/oficinas/")
      .then((data) => {
        if (cancelled) return;
        setOficinas(data);
        // Si la oficina guardada ya no existe o se desactivó, volver a "Todas".
        const guardada = readOficinaActiva();
        if (isAdmin && guardada && !data.some((oficina) => oficina.id === guardada)) {
          writeOficinaActiva(null);
          window.location.reload();
        }
      })
      .catch(() => {
        // Sin la lista de oficinas el navbar muestra solo el rol.
      });

    return () => {
      cancelled = true;
    };
  }, [isAdmin]);

  function cambiarOficina(value: string) {
    const nueva = value ? Number(value) : null;
    if (nueva === oficinaActiva) return;
    writeOficinaActiva(nueva);
    // Recargar para que todas las pantallas consulten con la nueva oficina.
    window.location.reload();
  }

  const oficinaPropia = oficinas.find((oficina) => oficina.id === session?.oficinaId);
  const oficinaSeleccionada = oficinas.find((oficina) => oficina.id === oficinaActiva);

  const loadNotifications = useCallback(async () => {
    try {
      const response = await apiFetch<NotificationPage>(
        "/api/v1/notificaciones/?page_size=6",
      );
      const next = response.items;
      const unread = next.filter((item) => !item.leida);
      if (knownIds.current) {
        const nueva = unread.find((item) => !knownIds.current?.has(item.id));
        if (nueva && pathname !== "/notificaciones") setToast(nueva);
      }
      knownIds.current = new Set(next.map((item) => item.id));
      setNotifications(next);
      setUnreadCount(response.unread);
    } catch {
      // The shell stays usable if notification polling fails.
    }
  }, [pathname]);

  async function markRead(item: Notificacion) {
    if (!item.leida) {
      await apiFetch<void>(`/api/v1/notificaciones/${item.id}/leer`, {
        method: "PATCH",
      });
      setNotifications((current) =>
        current.map((notification) =>
          notification.id === item.id ? { ...notification, leida: true } : notification,
        ),
      );
    }
    setBellOpen(false);
    setToast(null);
    router.push(item.href);
  }

  async function markAllRead() {
    await apiFetch<void>("/api/v1/notificaciones/leer-todas", { method: "PATCH" });
    setNotifications((current) => current.map((item) => ({ ...item, leida: true })));
    setUnreadCount(0);
    setToast(null);
    window.dispatchEvent(new Event("notifications-updated"));
  }

  useEffect(() => {
    void loadNotifications();
    const interval = window.setInterval(() => void loadNotifications(), 15_000);
    const refresh = () => void loadNotifications();
    window.addEventListener("notifications-updated", refresh);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("notifications-updated", refresh);
    };
  }, [loadNotifications]);

  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(null), 7000);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  useEffect(() => {
    setBellOpen(false);
  }, [pathname]);

  const visibleItems = navItems.filter((item) => {
    if (!item.adminOnly) {
      return true;
    }

    return isAdmin;
  });

  return (
    <div className="min-h-screen px-3 py-3 sm:px-4">
      <div className="mx-auto max-w-[1600px]">
        <header className="sticky top-3 z-30 rounded-lg border border-stone-800/10 bg-white shadow-sm">
          <div className="border-b border-stone-800/10 px-3 py-2">
            <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#facc15] text-xs font-black text-stone-900">
                  CC
                </div>
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-stone-500">
                    Crediconfiemos
                  </p>
                  <h1 className="text-sm font-semibold text-stone-950 sm:text-base">
                    Centro operativo
                  </h1>
                </div>
              </div>

              <div className="flex items-center gap-2 self-start lg:self-auto">
                <div className="relative">
                  <button
                    type="button"
                    title="Notificaciones"
                    aria-label="Abrir notificaciones"
                    onClick={() => setBellOpen((open) => !open)}
                    className="relative flex h-8 w-8 items-center justify-center rounded-md border border-stone-800/10 bg-white text-stone-700 transition hover:bg-stone-50"
                  >
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.8"
                      className="h-4 w-4"
                      aria-hidden="true"
                    >
                      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
                      <path d="M10 21h4" />
                    </svg>
                    {unreadCount > 0 ? (
                      <span className="absolute -right-1 -top-1 flex min-h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[9px] font-bold text-white">
                        {unreadCount > 99 ? "99+" : unreadCount}
                      </span>
                    ) : null}
                  </button>

                  {bellOpen ? (
                    <div className="absolute right-0 top-10 z-50 w-[min(340px,calc(100vw-2rem))] rounded-lg border border-stone-800/10 bg-white shadow-lg">
                      <div className="flex items-center justify-between border-b border-stone-800/10 px-3 py-2">
                        <p className="text-sm font-semibold text-stone-950">Notificaciones</p>
                        <button
                          type="button"
                          className="text-xs font-semibold text-teal-800 disabled:text-stone-400"
                          disabled={unreadCount === 0}
                          onClick={() => void markAllRead()}
                        >
                          Marcar leídas
                        </button>
                      </div>
                      <div className="max-h-80 divide-y divide-stone-800/10 overflow-y-auto">
                        {notifications.slice(0, 6).map((item) => (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => void markRead(item)}
                            className={[
                              "block w-full px-3 py-2.5 text-left transition hover:bg-teal-50",
                              item.leida
                                ? "bg-stone-50 text-stone-500"
                                : "bg-white text-stone-950",
                            ].join(" ")}
                          >
                            <p className={item.leida ? "text-xs font-medium text-stone-500" : "text-xs font-bold text-stone-950"}>{item.titulo}</p>
                            <p className={item.leida ? "mt-1 line-clamp-2 text-xs text-stone-400" : "mt-1 line-clamp-2 text-xs font-medium text-stone-700"}>
                              {item.mensaje}
                            </p>
                          </button>
                        ))}
                        {notifications.length === 0 ? (
                          <p className="px-4 py-8 text-center text-sm text-stone-500">
                            No hay notificaciones.
                          </p>
                        ) : null}
                      </div>
                      <Link
                        href="/notificaciones"
                        onClick={() => setBellOpen(false)}
                        className="block border-t border-stone-800/10 px-3 py-2 text-center text-xs font-semibold text-teal-800 hover:bg-stone-50"
                      >
                        Ver todas
                      </Link>
                    </div>
                  ) : null}
                </div>
                <div className="rounded-md border border-stone-800/10 bg-white px-2.5 py-1">
                  <p className="text-[10px] uppercase tracking-[0.16em] text-stone-500">
                    Sesión
                  </p>
                  <p className="max-w-[140px] truncate text-xs font-semibold text-stone-900 sm:max-w-[180px]">
                    {session?.nombre ?? "Sin usuario"}
                  </p>
                </div>
                {isAdmin ? (
                  <label
                    title="Elige qué oficina ver en todo el sistema"
                    className={[
                      "flex items-center gap-2 rounded-md border px-2.5 py-1",
                      oficinaSeleccionada
                        ? officeBoxClasses[oficinaSeleccionada.color ?? "stone"] ?? officeBoxClasses.stone
                        : "border-stone-800/10 bg-white",
                    ].join(" ")}
                  >
                    <span
                      aria-hidden="true"
                      className={[
                        "h-2 w-2 shrink-0 rounded-full",
                        oficinaSeleccionada
                          ? officeDotClasses[oficinaSeleccionada.color ?? "stone"] ?? officeDotClasses.stone
                          : "bg-stone-300",
                      ].join(" ")}
                    />
                    <span>
                      <span className="block text-[10px] uppercase tracking-[0.16em] text-stone-500">
                        Administrador · Viendo
                      </span>
                      <select
                        aria-label="Oficina que estás viendo"
                        value={oficinaActiva ?? ""}
                        onChange={(event) => cambiarOficina(event.target.value)}
                        className="max-w-[170px] cursor-pointer truncate bg-transparent text-xs font-semibold text-stone-900 outline-none sm:max-w-[220px]"
                      >
                        <option value="">Todas las oficinas</option>
                        {oficinas.map((oficina) => (
                          <option key={oficina.id} value={oficina.id}>
                            {oficina.nombre}
                          </option>
                        ))}
                      </select>
                    </span>
                  </label>
                ) : (
                  <div className="hidden rounded-md border border-stone-800/10 bg-white px-2.5 py-1 text-xs text-stone-600 sm:block">
                    {session?.rol ?? "sin rol"}
                    {oficinaPropia
                      ? ` · ${oficinaPropia.nombre}`
                      : session?.oficinaId
                        ? ` · Oficina ${session.oficinaId}`
                        : ""}
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => {
                    clearSession();
                    router.replace("/login");
                  }}
                  className="button-muted px-2.5 py-1.5 text-xs"
                >
                  Salir
                </button>
              </div>
            </div>
          </div>

          <div className="px-3 py-1.5">
            <nav className="flex flex-wrap gap-x-4 gap-y-1.5">
              {navSections.map((section) => {
                const items = visibleItems.filter((item) => item.section === section.key);
                if (items.length === 0) {
                  return null;
                }

                return (
                  <div key={section.key} className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-stone-400">
                      {section.label}
                    </span>
                    {items.map((item) => {
                      const active =
                        pathname === item.href || pathname.startsWith(`${item.href}/`);

                      return (
                        <Link
                          key={item.href}
                          href={item.href}
                          title={item.description}
                          className={[
                            "rounded-md border px-2 py-1 text-xs font-medium transition",
                            active
                              ? "border-teal-700/20 bg-teal-950 text-white"
                              : "border-stone-800/10 bg-white/60 text-stone-700 hover:bg-white",
                          ].join(" ")}
                        >
                          {item.label}
                        </Link>
                      );
                    })}
                  </div>
                );
              })}
            </nav>
          </div>
        </header>

        <main className="space-y-3 pt-3">{children}</main>
      </div>

      {toast ? (
        <button
          type="button"
          onClick={() => void markRead(toast)}
          className="fixed right-4 top-20 z-[60] w-[min(360px,calc(100vw-2rem))] rounded-lg border border-amber-600/20 bg-white p-3 text-left shadow-lg"
        >
          <div className="flex gap-3">
            <span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-amber-500" />
            <div>
              <p className="text-sm font-semibold text-stone-950">{toast.titulo}</p>
              <p className="mt-1 text-sm text-stone-600">{toast.mensaje}</p>
            </div>
          </div>
        </button>
      ) : null}
    </div>
  );
}
