import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../shared/auth/AuthContext";
import { routes } from "../../app/access";
import { api } from "../../shared/api/client";
import { PageHeader } from "../../shared/ui/PageHeader";
import { LoadingState, ErrorState } from "../../shared/ui/StateViews";
import { dateTime, titleCase } from "../../shared/formatting/format";
import type { FollowUp } from "../orders/OrderFollowUp";
type Worklist = { total: number; items: Array<Pick<FollowUp, "order_id" | "owner_name" | "owner_active" | "follow_up_at" | "overdue"> & { next_action: string | null; follow_up_recorded: boolean; external_order_ref: string; current_status: string }> };
const views = [{key:"all",name:"All outstanding"},{key:"mine",name:"Mine"},{key:"unassigned",name:"Unassigned"},{key:"overdue",name:"Overdue"},{key:"resolved",name:"Resolved"}];
export function FollowUpsPage() {
  const { user } = useAuth();
  const allowed = Boolean(user?.permissions.includes("order.read"));
  const logisticsAccess = Boolean(user && routes.find(route => route.key === "logistics")?.canAccess(user));
  const [params,setParams] = useSearchParams();
  const filter = views.some(view => view.key === params.get("view")) ? params.get("view")! : "all";
  const offset = Math.max(0, Number(params.get("offset")) || 0);
  const query = useQuery({queryKey:["logistics-follow-ups",filter,offset],enabled:allowed,queryFn:()=>api<Worklist>(`/logistics-follow-ups?filter=${filter}&limit=100&offset=${offset}`)});
  if (!allowed) return <p>You need order access to view follow-ups.</p>;
  return <div className="route-stack"><PageHeader kicker="Logistics" title="Follow-ups" copy="Open follow-ups and exceptions without a next owner. My work continues to show historical activity." actions={<Link className="dub-button dub-button-outline" to={logisticsAccess ? "/logistics" : "/orders"}>Back to {logisticsAccess ? "Logistics" : "Orders"}</Link>} />
    <nav className="ct-follow-up-filters" aria-label="Follow-up views">{views.map(view=><button type="button" key={view.key} className={`dub-button ${filter === view.key ? "dub-button-primary" : "dub-button-outline"}`} aria-pressed={filter===view.key} onClick={()=>setParams({view:view.key})}>{view.name}</button>)}</nav>
    {query.isLoading ? <LoadingState label="Loading follow-ups" /> : query.error ? <ErrorState message={query.error.message} onRetry={()=>void query.refetch()} /> : <><p>{query.data?.total || 0} {query.data?.total === 1 ? "order" : "orders"} {filter === "resolved" ? "with a resolved follow-up" : "needing follow-up"} in this view.</p><div className="ct-follow-up-list"><div className="ct-follow-up-row ct-follow-up-table-head" aria-hidden="true"><div>Order / stage</div><div>Next action</div><div>Owner</div><div>Next check</div></div>{query.data?.items.map(row=><article key={row.order_id} className="ct-follow-up-row">
      <div><Link to={`/orders/${row.order_id}#sec-follow-up`}>{row.external_order_ref}</Link><span>{titleCase(row.current_status)}</span></div>
      <div><span className="ct-follow-up-mobile-label">Next action</span>{row.next_action || "No follow-up recorded"}</div><div><span className="ct-follow-up-mobile-label">Owner</span>{row.owner_name || "Unassigned"}{row.owner_name && row.owner_active === false ? " (inactive)" : ""}</div><div className={row.overdue?"ct-follow-up-overdue":""}><span className="ct-follow-up-mobile-label">Next check</span>{row.overdue ? "Overdue · " : ""}{row.follow_up_at ? dateTime(row.follow_up_at) : "No date set"}</div>
    </article>)}</div>{!query.data?.items.length ? <p>No follow-ups match this view.</p> : null}
    <div className="hero-actions"><button type="button" className="dub-button dub-button-outline" disabled={!offset} onClick={()=>setParams({view:filter,offset:String(Math.max(0,offset-100))})}>Previous</button><button type="button" className="dub-button dub-button-outline" disabled={offset+100 >= (query.data?.total || 0)} onClick={()=>setParams({view:filter,offset:String(offset+100)})}>Next</button></div></>}
  </div>;
}
