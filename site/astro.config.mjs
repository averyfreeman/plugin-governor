import { defineConfig, passthroughImageService } from 'astro/config';
import starlight from '@astrojs/starlight';

export default defineConfig({
  site: 'https://averyfreeman.github.io',
  base: process.env.DOCS_BASE ?? '/plugin-governor',
  image: {
    service: passthroughImageService(),
  },
  integrations: [
    starlight({
      title: 'Governor',
      description:
        'Centralized multi-harness plugin, symlink, and Git submodule manager for locally developed coding-agent plugins.',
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
