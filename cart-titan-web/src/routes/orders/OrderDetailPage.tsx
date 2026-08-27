import { useNavigate, useParams } from "react-router-dom";
import { ErrorState } from "../../shared/ui/StateViews";
import { OrderDetailPanel } from "./OrderDetailPanel";

type Props = {
  routeKind: "orders" | "logistics" | "finance";
};

const listPathFor = (routeKind: Props["routeKind"]) => {
  if (routeKind === "logistics") return "/logistics";
  if (routeKind === "finance") return "/finance-review";
  return "/orders";
};

export const OrderDetailPage = ({ routeKind }: Props) => {
  const { orderId } = useParams();
  const navigate = useNavigate();

  if (!orderId) return <ErrorState message="Order detail route is missing an order ID." />;

  return (
    <OrderDetailPanel
      orderId={orderId}
      routeKind={routeKind}
      variant="page"
      onClose={() => navigate(listPathFor(routeKind))}
    />
  );
};
