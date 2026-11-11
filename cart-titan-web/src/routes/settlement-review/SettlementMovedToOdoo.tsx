import { ExternalLink } from "lucide-react";
import { useAuth } from "../../shared/auth/AuthContext";

export function SettlementMovedToOdoo() {
  const { user } = useAuth();
  return (
    <section className="dub-card">
      <h1>Settlements are managed in Odoo</h1>
      <p>Provider-paid settlements are recorded automatically. Review their payments, fees and any exceptions in Odoo Accounting.</p>
      {user?.settlement_odoo_url && (
        <a className="dub-button dub-button-primary" href={user.settlement_odoo_url} target="_blank" rel="noopener noreferrer">
          <ExternalLink size={16} /> Open Odoo settlements
        </a>
      )}
    </section>
  );
}
