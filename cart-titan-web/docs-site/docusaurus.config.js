const config = {
  title: "Cart Titan Docs",
  tagline: "BuyBetter order operations guide",
  favicon: "img/logo.svg",
  url: "https://orders.buybetter.ng",
  baseUrl: "/docs/",
  trailingSlash: true,
  organizationName: "buybetter",
  projectName: "cart-titan",
  onBrokenLinks: "throw",
  onBrokenMarkdownLinks: "warn",
  i18n: {
    defaultLocale: "en",
    locales: ["en"],
  },
  clientModules: [require.resolve("./src/js/docsAccess.js")],
  presets: [
    [
      "classic",
      {
        docs: {
          routeBasePath: "/",
          sidebarPath: "./sidebars.js",
        },
        blog: false,
        theme: {
          customCss: "./src/css/custom.css",
        },
      },
    ],
  ],
  themeConfig: {
    colorMode: {
      defaultMode: "light",
      disableSwitch: true,
      respectPrefersColorScheme: false,
    },
    navbar: {
      title: "Cart Titan Docs",
      logo: {
        alt: "BuyBetter",
      src: "img/logo.svg",
      },
      items: [
        { type: "docSidebar", sidebarId: "tutorialSidebar", position: "left", label: "Training" },
        { href: "https://orders.buybetter.ng/", label: "Open Cart Titan", position: "right" },
      ],
    },
    footer: {
      style: "light",
      copyright: "BuyBetter Operations Docs",
    },
  },
};

module.exports = config;
