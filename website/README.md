# The Covenant Scroll download page

Open `index.html` in a browser to preview the page. Its four installer links
use the beta packages in the sibling `desktop/dist` directory. Mac visitors
can select Apple silicon or Intel.

## Publish on Netlify Free

1. Publish the desktop installers as assets in the dedicated public GitHub
   releases repository described in the [project README](../README.md).
2. In `index.html`, replace each `../desktop/dist/…` link with the matching
   public release asset URL. Use the actual asset URLs from the release, since
   the local installers and workflow-generated installers use different names.
   Verify the four URLs while signed out of GitHub.
3. Drop the `website` folder into [Netlify Drop](https://app.netlify.com/drop).
   The page has no build step. Upload only the website folder.

[Netlify Free](https://www.netlify.com/pricing/) has a monthly limit of 300
credits. The installer files are served by GitHub Releases, which allows files
under 2 GiB each.

- [Netlify Drop quickstart](https://docs.netlify.com/start/quickstarts/netlify-drop-quickstart/)
- [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)
