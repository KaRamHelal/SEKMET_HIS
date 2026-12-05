const {
  CssExtractRspackPlugin,
  CopyRspackPlugin,
  DefinePlugin,
  container,
  util: { createHash },
} = require('@rspack/core');
const CleanWebpackPlugin = require('clean-webpack-plugin').CleanWebpackPlugin;
const HtmlWebpackPlugin = require('html-webpack-plugin');
const BundleAnalyzerPlugin = require('webpack-bundle-analyzer').BundleAnalyzerPlugin;
const WebpackPwaManifest = require('webpack-pwa-manifest');
const { basename, dirname, resolve } = require('path');
const { mkdirSync, readdirSync, statSync, readFileSync, writeFileSync } = require('node:fs');
const sass = require('sass-embedded');
const semver = require('semver');
const { removeTrailingSlash, getTimestamp } = require('./tools/helpers');

const { name, version, dependencies } = require('./package.json');
const sharedDependencies = require('./dependencies.json');
const frameworkVersion = require('@openmrs/esm-framework/package.json').version;

const timestamp = getTimestamp();
const production = 'production';
const allowedSuffixes = ['-app', '-widgets'];
const { ModuleFederationPlugin } = container;

const openmrsAddCookie = process.env.OMRS_ADD_COOKIE;
const openmrsApiUrl = removeTrailingSlash(process.env.OMRS_API_URL || '/openmrs');
const openmrsPublicPath = removeTrailingSlash(process.env.OMRS_PUBLIC_PATH || '/openmrs/spa');
const openmrsProxyTarget = process.env.OMRS_PROXY_TARGET || 'https://dev3.openmrs.org/';
const openmrsPageTitle = process.env.OMRS_PAGE_TITLE || 'OpenMRS';
const openmrsFavicon = process.env.OMRS_FAVICON || `${openmrsPublicPath}/favicon.ico`;
/**
 * Resolves the target environment from OMRS_ENV, falling back to NODE_ENV / build mode.
 *
 * Accepts aliases ("prod" → "production", "dev" → "development") and defaults
 * to "production" when nothing is set — so dev features are never accidentally
 * enabled in an unconfigured build.
 *
 * @param {string} buildMode rspack/webpack build mode ("production" | "development")
 * @returns {"production" | "development" | "test"}
 */
function resolveEnvironment(buildMode) {
  const raw = process.env.OMRS_ENV;

  if (raw) {
    switch (raw) {
      case 'production':
      case 'prod':
        return 'production';
      case 'development':
      case 'dev':
        return 'development';
      case 'test':
        return 'test';
      default:
        console.warn(`Unknown OMRS_ENV value "${raw}", defaulting to "production".`);
        return 'production';
    }
  }

  // No explicit OMRS_ENV — derive from NODE_ENV or build mode.
  // Only "development" is treated as development; everything else is production.
  const fallback = process.env.NODE_ENV || buildMode || '';
  return fallback === 'development' ? 'development' : 'production';
}
const openmrsOffline = process.env.OMRS_OFFLINE === 'enable';
const openmrsDefaultLocale = process.env.OMRS_ESM_DEFAULT_LOCALE || 'en';
const openmrsImportmapDef = process.env.OMRS_ESM_IMPORTMAP;
const openmrsImportmapUrl = process.env.OMRS_ESM_IMPORTMAP_URL || `${openmrsPublicPath}/importmap.json`;
const openmrsRoutesDef = process.env.OMRS_ROUTES;
const openmrsRoutesUrl = process.env.OMRS_ROUTES_URL || `${openmrsPublicPath}/routes.registry.json`;
const openmrsCoreApps = process.env.OMRS_ESM_CORE_APPS_DIR || resolve(__dirname, '../../apps');
const openmrsConfigUrls = (process.env.OMRS_CONFIG_URLS || '')
  .split(';')
  .filter((url) => url.length > 0)
  .map((url) => JSON.stringify(url))
  .join(', ');
const openmrsJsCssAssets = (process.env.OMRS_JS_CSS_ASSETS || '').split(';').filter((filePath) => filePath.length > 0);

const openmrsCleanBeforeBuild =
  (() => {
    try {
      return (
        process.env.OMRS_CLEAN_BEFORE_BUILD === undefined ||
        (typeof process.env.OMRS_CLEAN_BEFORE_BUILD === 'boolean' && process.env.OMRS_CLEAN_BEFORE_BUILD) ||
        (typeof process.env.OMRS_CLEAN_BEFORE_BUILD === 'string' &&
          process.env.OMRS_CLEAN_BEFORE_BUILD.toLowerCase() !== 'false')
      );
    } catch {
      // this is intensionally a no-op
    }

    return undefined;
  })() ?? true;

function checkDirectoryExists(dirName) {
  if (dirName) {
    try {
      return statSync(dirName).isDirectory();
    } catch {
      return false;
    }
  }
  return false;
}

function checkFileExists(filename) {
  if (filename) {
    try {
      return statSync(filename).isFile();
    } catch {
      return false;
    }
  }
  return false;
}

function checkDirectoryHasContents(dirName) {
  if (checkDirectoryExists(dirName)) {
    const contents = readdirSync(dirName);
    return contents.length > 0;
  } else {
    return false;
  }
}

// taken from: https://stackoverflow.com/a/6969486
// this function is CC BY-SA 4.0
function escapeRegExp(string) {
  return string.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * @param {Record<string, string>} env
 * @param {Array<string>} argv
 * @returns {import("@rspack/core").Configuration}
 */
module.exports = (env, argv = []) => {
  const mode = argv.mode || process.env.NODE_ENV || production;
  const outDir = mode === production ? 'dist' : 'lib';
  const isProd = mode === 'production';
  const openmrsEnvironment = resolveEnvironment(mode);
  const appPatterns = [];

  const coreImportmap = {
    imports: {},
  };

  const coreRoutes = {};

  if (!isProd && checkDirectoryExists(openmrsCoreApps)) {
    readdirSync(openmrsCoreApps).forEach((dir) => {
      const appDir = resolve(openmrsCoreApps, dir);
      if (checkDirectoryExists(appDir)) {
        const { name, browser } = require(resolve(appDir, 'package.json'));
        const distDir = resolve(appDir, dirname(browser));
        if (allowedSuffixes.some((suffix) => name.endsWith(suffix))) {
          if (checkDirectoryHasContents(distDir)) {
            appPatterns.push({
              from: distDir,
              to: dir,
            });

            coreImportmap.imports[name] = `./${dir}/${basename(browser)}`;

            const routesFile = resolve(distDir, 'routes.json');
            if (checkFileExists(routesFile)) {
              coreRoutes[name] = JSON.parse(readFileSync(routesFile));
            }
          } else {
            console.warn(`Not serving ${name} because couldn't find ${distDir}`);
          }
        }
      }
    });
  }

  const assetsPatterns = openmrsJsCssAssets.map((asset) => ({ from: asset, to: 'assets' }));

  // Compile the styleguide SCSS to CSS outside of rspack so it's a pure static file
  // with no JS involvement. The result is content-hashed for long-term caching.
  // Sass preserves @import of .css files as plain CSS @import rules rather than
  // inlining them, so we strip those out and prepend the actual file contents.
  //
  // node_modules root, resolved via a real dependency (not a fixed '../../..'
  // depth): this file assumed openmrs-esm-core was the outermost workspace, so
  // 3 levels up was always its own node_modules. That's no longer true once
  // this repo is nested one level deeper inside a larger workspace - resolving
  // through '@carbon/styles' itself keeps this correct regardless of nesting.
  const nodeModulesDir = dirname(dirname(dirname(require.resolve('@carbon/styles/package.json'))));
  const sassOutput = sass.compile(require.resolve('@openmrs/esm-styleguide/styles'), {
    style: isProd ? 'compressed' : 'expanded',
    quietDeps: true,
    loadPaths: [nodeModulesDir],
  }).css;

  const cssImportRegex = /@import\s*["']([^"']+)["']\s*;?\n?/g;
  const inlinedImports = [];
  const strippedCSS = sassOutput.replace(cssImportRegex, (_, importPath) => {
    const resolvedPath = resolve(nodeModulesDir, importPath);
    if (checkFileExists(resolvedPath)) {
      inlinedImports.push(readFileSync(resolvedPath, 'utf-8'));
    } else {
      console.warn(`Could not resolve CSS import: ${importPath}`);
      return `@import "${importPath}";\n`;
    }
    return '';
  });
  // Rewrite url("~package/path") references to url("fonts/filename") and collect
  // the actual font file paths so they can be copied to dist/fonts/.
  const fontAssets = new Set();
  const resolvedCSS = (inlinedImports.join('\n') + strippedCSS).replace(
    /url\(["']?~([^"')]+)["']?\)/g,
    (_, assetPath) => {
      const resolvedPath = resolve(nodeModulesDir, assetPath);
      if (checkFileExists(resolvedPath)) {
        fontAssets.add(resolvedPath);
        return `url("fonts/${basename(resolvedPath)}")`;
      }
      console.warn(`Could not resolve font asset: ${assetPath}`);
      return `url("${assetPath}")`;
    },
  );
  const styleguideCSS = resolvedCSS;
  let openmrsCssFilename = 'openmrs.css';
  if (isProd) {
    const cssHash = createHash('sha256').update(styleguideCSS).digest('hex').slice(0, 16);
    openmrsCssFilename = `openmrs.${cssHash}.css`;
  }

  const cssTmpDir = resolve(__dirname, '.tmp');
  mkdirSync(cssTmpDir, { recursive: true });
  writeFileSync(resolve(cssTmpDir, openmrsCssFilename), styleguideCSS);

  const fontPatterns = [...fontAssets].map((fontPath) => ({ from: fontPath, to: 'fonts' }));

  return {
    entry: resolve(__dirname, 'src/index.ts'),
    output: {
      filename: isProd ? 'openmrs.[contenthash].js' : 'openmrs.js',
      chunkFilename: '[chunkhash].js',
      path: resolve(__dirname, outDir),
      publicPath: '',
      hashFunction: 'xxhash64',
    },
    target: 'web',
    // Module Federation v1.5 is incompatible with lazy compilation
    lazyCompilation: false,
    devServer: {
      compress: true,
      open: [`${openmrsPublicPath}/`.substring(1)],
      devMiddleware: {
        publicPath: `${openmrsPublicPath}/`,
      },
      historyApiFallback: {
        rewrites: [
          {
            from: new RegExp(`^${escapeRegExp(openmrsPublicPath)}/.*(?!\\.(?!html).+$)`),
            to: `${openmrsPublicPath}/index.html`,
          },
        ],
      },
      proxy: [
        {
          /**
           * @param {String} path
           */
          context(path) {
            if (!path) {
              return false;
            }

            if (path.startsWith(openmrsPublicPath)) {
              if (basename(path).indexOf('.') >= 0) {
                return true;
              } else {
                return false;
              }
            }

            if (path.startsWith(openmrsApiUrl)) {
              return true;
            }

            return false;
          },
          target: openmrsProxyTarget,
          changeOrigin: true,
          /**
           * @param {Request} proxyReq
           */
          onProxyReq(proxyReq) {
            if (openmrsAddCookie) {
              const origCookie = proxyReq.getHeader('cookie');
              const newCookie = `${origCookie};${openmrsAddCookie}`;
              proxyReq.setHeader('cookie', newCookie);
            }
          },
          /**
           * @param {Response} proxyRes
           */
          onProxyRes(proxyRes) {
            if (proxyRes.headers) {
              delete proxyRes.headers['content-security-policy'];
            }
          },
          /**
           * @param {string} path
           * @param {Request} req
           * @returns {string}
           */
          pathRewrite(path) {
            if (path.startsWith(openmrsPublicPath)) {
              const matcher = /^.*\/([^\/]*\.(?!html|js)[^.]+)$/i.exec(path);
              if (matcher) {
                return `${openmrsPublicPath}/${matcher[1]}`;
              }
            }

            return path;
          },
        },
      ],
      static: ['src/assets'],
    },
    watchOptions: {
      ignored: ['.git', 'test-results'],
    },
    mode,
    devtool: isProd ? 'hidden-nosources-source-map' : 'eval-source-map',
    module: {
      rules: [
        {
          test: /openmrs-esm-styleguide\.css$/,
          use: [
            isProd
              ? { loader: require.resolve(CssExtractRspackPlugin.loader) }
              : { loader: require.resolve('style-loader') },
            { loader: require.resolve('css-loader') },
          ],
        },
        {
          test: /\.css$/,
          exclude: [/openmrs-esm-styleguide\.css$/],
          use: [
            isProd
              ? { loader: require.resolve(CssExtractRspackPlugin.loader) }
              : { loader: require.resolve('style-loader') },
            { loader: require.resolve('css-loader') },
          ],
        },
        {
          test: /\.s[ac]ss$/,
          use: [
            isProd
              ? { loader: require.resolve(CssExtractRspackPlugin.loader) }
              : { loader: require.resolve('style-loader') },
            { loader: require.resolve('css-loader') },
            {
              loader: require.resolve('sass-loader'),
              // loadPaths: same nodeModulesDir computed above for the pre-compiled
              // styleguide stylesheet (line ~191) - without it, any other packed
              // app's own .scss importing '@carbon/styles' can't resolve it once
              // sass-loader runs from a different working directory (confirmed:
              // "openmrs build" from /app fails here even though the styleguide's
              // own precompiled CSS - the only sass.compile() call with loadPaths
              // set - succeeds).
              options: { sassOptions: { quietDeps: true, loadPaths: [nodeModulesDir] } },
            },
          ],
        },
        {
          test: /\.(woff|woff2|png)?$/,
          type: 'asset/resource',
        },
        {
          test: /\.(svg|html)$/,
          type: 'asset/source',
        },
        {
          test: /\.(j|t)sx?$/,
          use: [
            {
              loader: 'builtin:swc-loader',
            },
          ],
        },
      ],
    },
    optimization: {
      splitChunks: {
        maxAsyncRequests: Infinity,
        maxInitialRequests: 1,
        cacheGroups: {
          default: {
            minChunks: 1,
            reuseExistingChunk: true,
          },
        },
      },
    },
    resolve: {
      mainFields: ['module', 'main'],
      extensions: ['.ts', '.tsx', '.js', '.jsx', '.css', '.scss'],
      fallback: {
        http: false,
        stream: false,
        https: false,
        zlib: false,
        url: false,
      },
      alias: {
        '@openmrs/esm-framework': '@openmrs/esm-framework/src/internal',
        'lodash.debounce': 'lodash-es/debounce',
        'lodash.findlast': 'lodash-es/findLast',
        'lodash.isequal': 'lodash-es/isEqual',
        'lodash.omit': 'lodash-es/omit',
        'lodash.throttle': 'lodash-es/throttle',
        // ugly, stupid hack to support dynamic translation resolution here
        '@openmrs/esm-translations/translations': resolve(
          dirname(require.resolve('@openmrs/esm-translations/package.json')),
          'translations',
        ),
      },
    },
    plugins: [
      openmrsCleanBeforeBuild && new CleanWebpackPlugin(),
      new HtmlWebpackPlugin({
        inject: false,
        scriptLoading: 'blocking',
        publicPath: openmrsPublicPath,
        template: resolve(__dirname, 'src/index.ejs'),
        templateParameters: {
          openmrsApiUrl,
          openmrsPublicPath,
          openmrsFavicon,
          openmrsPageTitle,
          openmrsDefaultLocale,
          openmrsImportmapDef,
          openmrsImportmapUrl,
          openmrsRoutesDef,
          openmrsRoutesUrl,
          openmrsOffline,
          openmrsEnvironment,
          openmrsConfigUrls,
          openmrsCoreImportmap: appPatterns.length > 0 && JSON.stringify(coreImportmap),
          openmrsCoreRoutes: Object.keys(coreRoutes).length > 0 && JSON.stringify(coreRoutes),
          openmrsCssFilename,
          openmrsExtraAssets: openmrsJsCssAssets.map((fileName) => 'assets/' + basename(fileName)),
        },
      }),
      new WebpackPwaManifest({
        name: openmrsPageTitle,
        short_name: openmrsPageTitle,
        publicPath: openmrsPublicPath,
        description: 'SEKMET open-source hospital information system.',
        background_color: '#ffffff',
        theme_color: '#071f45',
        icons: [
          {
            src: resolve(__dirname, 'src/assets/logo-512.png'),
            sizes: [96, 128, 144, 192, 256, 384, 512],
          },
        ],
      }),
      new CopyRspackPlugin({
        patterns: [
          { from: resolve(__dirname, 'src/assets') },
          { from: resolve(cssTmpDir, openmrsCssFilename), to: openmrsCssFilename },
          ...fontPatterns,
          ...appPatterns,
          ...assetsPatterns,
        ],
      }),
      new ModuleFederationPlugin({
        name,
        shared: sharedDependencies.reduce((obj, depName) => {
          // This just attempts to align the requiredVersion with what we usually have in peerDependencies
          let version = dependencies[depName];

          if (version) {
            if (version.startsWith('^')) {
              version = `${semver.parse(version.slice(1)).major}.x`;
            } else if (version.startsWith('~')) {
              const semVer = semver.parse(version.slice(1));
              version = `${semVer.major}.${semVer.minor}.x`;
            } else if (version === 'workspace:*') {
              version = `${semver.parse(require(`${depName}/package.json`).version).major}.X`;
            }
          }

          if (depName === 'swr') {
            // SWR is annoying with Module Federation
            // See: https://github.com/webpack/webpack/issues/16125 and https://github.com/vercel/swr/issues/2356
            obj['swr/_internal'] = {
              requiredVersion: version,
              strictVersion: false,
              singleton: true,
              import: 'swr/_internal',
              shareKey: 'swr/_internal',
              shareScope: 'default',
              version: require('swr/package.json').version,
            };
          } else {
            obj[depName] = {
              requiredVersion: version ?? false,
              strictVersion: false,
              singleton: true,
              import: depName,
              shareKey: depName,
              shareScope: 'default',
            };
          }
          return obj;
        }, {}),
      }),
      isProd &&
        new CssExtractRspackPlugin({
          filename: '[contenthash].css',
          ignoreOrder: true,
        }),
      new DefinePlugin({
        'process.env.BUILD_VERSION': JSON.stringify(`${version}-${timestamp}`),
        'process.env.FRAMEWORK_VERSION': JSON.stringify(frameworkVersion),
        'process.env.NODE_ENV': JSON.stringify(mode),
      }),
      new BundleAnalyzerPlugin({
        analyzerMode: env?.analyze ? 'static' : 'disabled',
      }),
    ].filter(Boolean),
    ignoreWarnings: [/.*InjectManifest has been called multiple times.*/],
  };
};
