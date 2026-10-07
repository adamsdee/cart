async function exposeFinanceDocsWhenAllowed() {
  try {
    const response = await fetch("/api/auth/docs-access/finance", {
      credentials: "include",
    });
    if (response.status === 204) {
      document.body.classList.add("bb-finance-docs-allowed");
    }
  } catch {
    document.body.classList.remove("bb-finance-docs-allowed");
  }
}

if (typeof window !== "undefined") {
  exposeFinanceDocsWhenAllowed();
}
