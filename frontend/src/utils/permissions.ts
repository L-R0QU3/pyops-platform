import type { User } from "../services/auth";

/** Solo para decidir qué mostrar: el backend es quien impone los permisos. */
export const canWrite = (user: User | null) => user?.role === "admin" || user?.role === "technician";
