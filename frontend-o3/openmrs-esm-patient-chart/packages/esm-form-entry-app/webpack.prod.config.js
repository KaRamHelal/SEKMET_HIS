// angular.json's production configuration already sets `sourceMap: false`, but
// ngx-build-plus merges this file over Angular's generated webpack config and
// `devtool` is a top-level webpack option, so webpack.config.js's
// `hidden-nosources-source-map` silently won and .map files shipped anyway -
// confirmed in the deployed image, where
// openmrs-esm-form-entry-app-12.3.4/1533.*.js.map is 276.6K next to its 1.4M
// bundle. Generating those mappings across the whole AOT graph is pure cost for
// an artifact nothing consumes. Turn devtool off for production only; the base
// config keeps eval-source-map for `ng serve`.
module.exports = { ...require('./webpack.config'), devtool: false };
