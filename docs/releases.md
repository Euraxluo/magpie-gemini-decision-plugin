# Publishing releases

Pushing a tag such as `v0.3.0` starts `.github/workflows/publish.yml`. It runs the existing source, documentation, package and unit checks on Node.js 20, 22 and 24 before publishing to npmjs. The tag must match `package.json` and point to a commit already on `main`.

The publishing job uses Node.js 24 and npm Trusted Publishing with OIDC. npm verifies the GitHub repository and workflow identity; no npm token is stored in GitHub Actions. Published versions include provenance linking them to the workflow and source commit.

## One-time npm setup

Configure the trusted publisher for `magpie-gemini-decision-plugin`:

- GitHub owner: `huangdijia`
- Repository: `magpie-gemini-decision-plugin`
- Workflow file: `publish.yml`
- Allowed operation: direct `npm publish`
- Environment: leave empty

With an npm version supporting `npm trust`, a package maintainer can configure it using:

```sh
npm trust github magpie-gemini-decision-plugin \
  --repo huangdijia/magpie-gemini-decision-plugin \
  --file publish.yml --allow-publish
```

npm requires interactive account authentication for this setup. See [npm Trusted Publishing](https://docs.npmjs.com/trusted-publishers/).

## Release procedure

1. Update the package version and relevant documentation, then commit and push to `main`.
2. Confirm CI passes for that commit.
3. Create and push the matching tag:

```sh
git tag -a v0.3.0 -m "Release v0.3.0"
git push origin v0.3.0
```

Stable versions publish under `latest`; versions with a prerelease suffix publish under `next`. A failed verification or mismatched tag prevents publication. npm versions are immutable, so a correction to an already published version needs a new version and tag.

After the workflow succeeds, confirm registry availability and installation. npm processing and search indexing can finish later than the publish command. Magpie discovery also requires plugin keywords; the package includes `opencode-plugin` for that filter. The installed plugin's **Options** editor reads the `magpie.options` template in the package metadata.
