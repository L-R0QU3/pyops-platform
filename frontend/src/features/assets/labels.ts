export const FIELD_LABELS: Record<string, string> = {
  name: "Nombre",
  inventory_code: "Código de inventario",
  asset_type: "Tipo",
  manufacturer: "Fabricante",
  model: "Modelo",
  serial_number: "N.º de serie",
  ip_address: "Dirección IP",
  operating_system: "Sistema operativo",
  location: "Ubicación",
  responsible: "Responsable",
  status: "Estado",
  acquisition_date: "Fecha de adquisición",
  warranty_until: "Garantía hasta",
  notes: "Observaciones",
};

export const TYPE_SUGGESTIONS = ["Laptop", "Escritorio", "Servidor", "Monitor", "Impresora", "Router", "Switch", "Teléfono", "Otro"];

export const ACTION_LABELS: Record<string, string> = {
  asset_created: "Creado",
  asset_updated: "Modificado",
  asset_archived: "Archivado",
  asset_restored: "Restaurado",
};
