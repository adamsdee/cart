const sidebars = {
  tutorialSidebar: [
    "index",
    "order-processing",
    "customer-service",
    "logistics",
    {
      type: "category",
      label: "Finance",
      items: ["finance", "settlement-review"],
    },
    "rules",
  ],
};

module.exports = sidebars;
