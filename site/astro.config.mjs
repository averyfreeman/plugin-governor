import { defineConfig, passthroughImageService } from 'astro/config';
import starlight from '@astrojs/starlight';

const docsBase = process.env.DOCS_BASE ?? '/plugin-governor';

export default defineConfig({
  site: 'https://averyfreeman.github.io',
  base: docsBase,
  image: {
    service: passthroughImageService(),
  },
  integrations: [
    starlight({
      title: 'Governor',
      description:
        'Centralized multi-harness plugin, symlink, and Git submodule manager for locally developed coding-agent plugins.',
      logo: {
        src: './src/assets/logo.svg',
      },
      favicon: '/favicon.svg',
      head: [
        { tag: 'link', attrs: { rel: 'icon', type: 'image/png', href: `${docsBase}/favicon-96x96.png`, sizes: '96x96' } },
        { tag: 'link', attrs: { rel: 'shortcut icon', href: `${docsBase}/favicon.ico` } },
        { tag: 'link', attrs: { rel: 'apple-touch-icon', sizes: '180x180', href: `${docsBase}/apple-touch-icon.png` } },
        { tag: 'link', attrs: { rel: 'manifest', href: `${docsBase}/manifest.json` } },
        { tag: 'meta', attrs: { name: 'theme-color', content: '#c7994f' } },
      ],
      social: [
        {
          icon: 'github',
          label: 'GitHub',
          href: 'https://github.com/averyfreeman/plugin-governor',
        },
      ],
      sidebar: [
        {
          label: 'Guides',
          items: [
            { label: 'Getting Started', slug: 'guides/getting-started' },
            { label: 'Configuration', slug: 'guides/configuration' },
            { label: 'Sync & Submodules', slug: 'guides/sync-and-submodules' },
            { label: 'Legacy Cleanup', slug: 'guides/cleanup' },
            { label: 'Terminal Demo', slug: 'guides/demo' },
          ],
        },
        {
          label: 'Architecture',
          items: [
            { label: 'Core Component Blueprint', slug: 'architecture/blueprint' },
            { label: 'Domain Vocabulary', slug: 'architecture/vocabulary' },
          ],
        },
        {
          label: 'Reference',
          items: [{ label: 'Python API Reference', slug: 'reference/api' }],
        },
      ],
    }),
  ],
});
