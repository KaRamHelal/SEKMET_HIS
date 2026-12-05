import groovy.json.JsonOutput
import groovy.json.JsonSlurper

import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.time.Instant
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/*
 * Builds one deterministic SRX OCL export from the content packages already
 * staged by the distro reactor. The source archives remain immutable; only the
 * generated target tree is replaced with the composite bundle.
 */

def sha256 = { byte[] bytes ->
    MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString()
}

def canonicalize
canonicalize = { value ->
    if (value instanceof Map) {
        def sorted = new TreeMap<String, Object>()
        value.each { key, child -> sorted[key.toString()] = canonicalize(child) }
        return sorted
    }
    if (value instanceof List) {
        return value.collect { child -> canonicalize(child) }
    }
    value
}

def canonicalJson = { value ->
    JsonOutput.toJson(canonicalize(value)).getBytes(StandardCharsets.UTF_8)
}

def parseTimestamp = { Object raw ->
    if (raw == null || raw.toString().trim().isEmpty()) {
        return null
    }
    String value = raw.toString().trim()
    try {
        return Instant.parse(value)
    } catch (Exception ignored) {
        try {
            return OffsetDateTime.parse(value).toInstant()
        } catch (Exception ignoredAgain) {
            return LocalDateTime.parse(value).toInstant(ZoneOffset.UTC)
        }
    }
}

def archiveTimestamp = { File archive ->
    def matcher = archive.name =~ /\.(\d{4}-\d{2}-\d{2})_(\d{6})\.zip$/
    if (!matcher.find()) {
        return null
    }
    LocalDateTime.parse("${matcher.group(1)}T${matcher.group(2)}",
            DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HHmmss")).toInstant(ZoneOffset.UTC)
}

def inputRoot = new File(project.build.directory,
        "${project.artifactId}-${project.version}/configs/openmrs/initializer_config/ocl")
if (!inputRoot.isDirectory()) {
    throw new IllegalStateException("OCL input directory is absent: ${inputRoot}")
}

File repositoryRoot = new File(System.getProperty('maven.multiModuleProjectDirectory')).canonicalFile
def sourceOwners = [
        referenceapplication       : new File(repositoryRoot,
                'platform/openmrs-content-referenceapplication/configuration/backend_configuration/ocl'),
        'referenceapplication-demo': new File(repositoryRoot,
                'platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/ocl'),
        'ozone-distro'             : new File(repositoryRoot,
                'ozone/ozone/distro/configs/openmrs/initializer_config/ocl')
]
def expectedArchives = [:]
sourceOwners.each { packageName, sourceRoot ->
    if (!sourceRoot.isDirectory()) {
        throw new IllegalStateException("OCL source directory is absent: ${sourceRoot}")
    }
    sourceRoot.eachFile { file ->
        if (file.isFile() && file.name.endsWith('.zip')) {
            String relativePath = "${packageName}/${file.name}"
            if (expectedArchives.containsKey(relativePath)) {
                throw new IllegalStateException("Duplicate OCL source archive path: ${relativePath}")
            }
            expectedArchives[relativePath] = sha256(file.bytes)
        }
    }
}
if (expectedArchives.isEmpty()) {
    throw new IllegalStateException('Pinned OCL source inventory is empty')
}

def stagedArchives = [:]
inputRoot.eachFileRecurse { file ->
    if (file.isFile() && file.name.endsWith('.zip') && file.name != 'srx-ocl-bundle.zip') {
        String relativePath = inputRoot.toPath().relativize(file.toPath()).toString().replace(File.separator, '/')
        if (stagedArchives.containsKey(relativePath)) {
            throw new IllegalStateException("Duplicate staged OCL archive path: ${relativePath}")
        }
        stagedArchives[relativePath] = file
    }
}

def missing = expectedArchives.keySet().findAll { !stagedArchives.containsKey(it) }.sort()
def mismatched = expectedArchives.keySet().findAll { path ->
    stagedArchives.containsKey(path) && sha256(stagedArchives[path].bytes) != expectedArchives[path]
}.sort()
if (!missing.isEmpty() || !mismatched.isEmpty()) {
    throw new IllegalStateException("OCL staged source inventory mismatch: missing=${missing}, mismatched=${mismatched}")
}

def unexpected = stagedArchives.keySet().findAll { !expectedArchives.containsKey(it) }.sort()
unexpected.each { path ->
    if (!stagedArchives[path].delete()) {
        throw new IllegalStateException("Unable to remove stale generated OCL archive: ${path}")
    }
    log.warn("Removed stale generated OCL archive: ${path}")
}
def archives = expectedArchives.keySet().sort().collect { stagedArchives[it] }

def candidates = [concepts: [:].withDefault { [] }, mappings: [:].withDefault { [] }]
def inputs = []

archives.each { archive ->
    byte[] archiveBytes = archive.bytes
    Instant exportedAt = archiveTimestamp(archive)
    def zip = new ZipFile(archive)
    try {
        def entry = zip.getEntry('export.json')
        if (entry == null) {
            throw new IllegalStateException("OCL archive has no export.json: ${archive}")
        }
        def export = new JsonSlurper().parse(zip.getInputStream(entry), 'UTF-8')
        def relativePath = inputRoot.toPath().relativize(archive.toPath()).toString().replace(File.separator, '/')
        def input = [
                path               : relativePath,
                sha256             : sha256(archiveBytes),
                collection_url     : export.url,
                collection_version : export.version,
                collection_updated_on: export.updated_on,
                archive_exported_at: exportedAt?.toString(),
                concepts           : (export.concepts ?: []).size(),
                mappings           : (export.mappings ?: []).size()
        ]
        inputs << input

        ['concepts', 'mappings'].each { kind ->
            (export[kind] ?: []).each { item ->
                String url = item.url
                if (url == null || url.trim().isEmpty()) {
                    throw new IllegalStateException("${kind} item without canonical url in ${relativePath}")
                }
                byte[] payload = canonicalJson(item)
                Instant freshness = null
                for (String field : ['version_updated_on', 'version_created_on', 'updated_on']) {
                    freshness = parseTimestamp(item[field])
                    if (freshness != null) {
                        break
                    }
                }
                candidates[kind][url] << [
                        item               : item,
                        source             : relativePath,
                        payload_sha256     : sha256(payload),
                        version_url        : item.version_url,
                        freshness          : freshness,
                        archive_exported_at: exportedAt
                ]
            }
        }
    } finally {
        zip.close()
    }
}

def collisions = []
def selected = [:]

['concepts', 'mappings'].each { kind ->
    selected[kind] = []
    candidates[kind].keySet().sort().each { url ->
        List group = candidates[kind][url]
        def chosen
        if (group.collect { it.payload_sha256 }.toSet().size() == 1) {
            chosen = group.sort { it.source }.last()
        } else {
            if (group.any { it.freshness == null }) {
                throw new IllegalStateException("Cannot compare ${kind} revisions without timestamps: ${url}")
            }
            Instant newest = group.collect { it.freshness }.max()
            List freshest = group.findAll { it.freshness == newest }
            if (freshest.size() == 1) {
                chosen = freshest[0]
            } else if (freshest.collect { it.payload_sha256 }.toSet().size() == 1) {
                chosen = freshest.sort { it.source }.last()
            } else {
                def versionUrls = freshest.collect { it.version_url }.toSet()
                if (versionUrls.size() != 1 || versionUrls.first() == null) {
                    throw new IllegalStateException("Conflicting equal-time ${kind} revisions: ${url}")
                }
                if (freshest.any { it.archive_exported_at == null }) {
                    throw new IllegalStateException("Cannot resolve equal-version archive chronology: ${url}")
                }
                Instant newestArchive = freshest.collect { it.archive_exported_at }.max()
                List newestExports = freshest.findAll { it.archive_exported_at == newestArchive }
                if (newestExports.collect { it.payload_sha256 }.toSet().size() != 1) {
                    throw new IllegalStateException("Divergent ${kind} payloads remain tied: ${url}")
                }
                chosen = newestExports.sort { it.source }.last()
            }
        }

        selected[kind] << chosen.item
        if (group.size() > 1) {
            collisions << [
                    type      : kind == 'concepts' ? 'concept' : 'mapping',
                    url       : url,
                    selected  : [source: chosen.source, version_url: chosen.version_url,
                                 freshness: chosen.freshness?.toString(), payload_sha256: chosen.payload_sha256],
                    rejected  : group.findAll { !it.is(chosen) }.collect {
                        [source: it.source, version_url: it.version_url,
                         freshness: it.freshness?.toString(), payload_sha256: it.payload_sha256]
                    }.sort { it.source }
            ]
        }
    }
}

// OpenMRS stores a concept only when, per locale, no name repeats (trimmed and
// case-insensitively, short names excepted), no name is empty, and at most one name
// is fully specified, one short and one locale-preferred (ConceptValidator).
// CIEL content on OCL does not always hold that, and the importer then rejects
// the concept and every mapping from it. The selected revision is normalized
// to those rules and each change is recorded in the manifest (HIS-0020 D204).
def nameViolations = { Map concept ->
    List found = []
    ((concept.names ?: []) as List).groupBy { it.locale }.each { locale, names ->
        if (names.any { (it.name ?: '').toString().trim().isEmpty() }) {
            found << "empty name in ${locale}"
        }
        [['FULLY_SPECIFIED', 'fully specified'], ['SHORT', 'short']].each { type, label ->
            if (names.count { it.name_type == type } > 1) {
                found << "several ${label} names in ${locale}"
            }
        }
        if (names.count { it.locale_preferred == true } > 1) {
            found << "several preferred names in ${locale}"
        }
        List texts = names.findAll { it.name_type != 'SHORT' }.collect { it.name.toString().trim().toLowerCase() }
        if (texts.size() != texts.toSet().size()) {
            found << "repeated name in ${locale}"
        }
    }
    found
}
def nameRank = { Map name ->
    name.name_type == 'FULLY_SPECIFIED' ? 0 : (name.locale_preferred == true ? 1 : (name.name_type == 'SHORT' ? 3 : 2))
}
def nameNormalizations = []
selected.concepts = selected.concepts.collect { Map concept ->
    if (!concept.retired && !nameViolations(concept).isEmpty()) {
        List names = ((concept.names ?: []) as List).collect { new LinkedHashMap(it) }
        List dropped = []
        List demoted = []
        names.findAll { (it.name ?: '').toString().trim().isEmpty() }.each { dropped << it }
        names.removeAll { (it.name ?: '').toString().trim().isEmpty() }
        names.groupBy { it.locale }.each { locale, group ->
            List fullySpecified = group.findAll { it.name_type == 'FULLY_SPECIFIED' }
            Map keptFullySpecified = fullySpecified.find { it.locale_preferred == true } ?: (fullySpecified ? fullySpecified[0] : null)
            fullySpecified.findAll { !it.is(keptFullySpecified) }.each { it.name_type = null; demoted << it }
            List shortNames = group.findAll { it.name_type == 'SHORT' }
            shortNames.drop(1).each { it.name_type = null; demoted << it }
            List preferred = group.findAll { it.locale_preferred == true }
            Map keptPreferred = preferred.find { it.is(keptFullySpecified) } ?: (preferred ? preferred[0] : null)
            preferred.findAll { !it.is(keptPreferred) }.each { it.locale_preferred = false; demoted << it }
            Set seen = [] as Set
            group.findAll { it.name_type != 'SHORT' }
                    .withIndex().sort { a, b -> nameRank(a[0]) <=> nameRank(b[0]) ?: a[1] <=> b[1] }
                    .collect { it[0] }
                    .each { name ->
                        if (!seen.add(name.name.toString().trim().toLowerCase())) {
                            dropped << name
                        }
                    }
        }
        names.removeAll { name -> dropped.any { it.is(name) } }
        concept = new LinkedHashMap(concept)
        concept.names = names
        nameNormalizations << [
                url    : concept.url,
                dropped: dropped.collect { [locale: it.locale, name: it.name, name_type: it.name_type] },
                demoted: demoted.findAll { d -> !dropped.any { it.is(d) } }
                        .collect { [locale: it.locale, name: it.name] }
        ]
    }
    concept
}
def unresolvedNames = selected.concepts.findAll { !it.retired && !nameViolations(it).isEmpty() }
if (!unresolvedNames.isEmpty()) {
    throw new IllegalStateException("Concepts OpenMRS would reject after name normalization: " +
            unresolvedNames.collect { "${it.url} ${nameViolations(it)}" })
}

if (selected.concepts.size() != 7955 || selected.mappings.size() != 40882) {
    throw new IllegalStateException("Unexpected canonical OCL counts: " +
            "${selected.concepts.size()} concepts, ${selected.mappings.size()} mappings")
}

def conceptUrls = selected.concepts.collect { it.url }.toSet()
def missingFromConcepts = selected.mappings.collect { it.from_concept_url }
        .findAll { it != null && !it.toString().trim().isEmpty() && !conceptUrls.contains(it) }.toSet().sort()
if (!missingFromConcepts.isEmpty()) {
    throw new IllegalStateException("Mappings reference absent from-concepts: ${missingFromConcepts}")
}

// The importer stores CONCEPT-SET and Q-AND-A mappings as concept-to-concept
// links and rejects one whose target is neither an imported concept nor
// reachable through a SAME-AS mapping; with Initializer's fail_on_error that
// stops OpenMRS startup. CIEL still lists retired drugs as set members, and
// 5088 is defined only later by a Reference Application CSV. Such mappings are
// dropped and recorded (HIS-0020 D205). The count is exact, so a new gap fails
// the build instead of disappearing.
def sameAsTargets = selected.mappings.findAll { it.map_type == 'SAME-AS' && !it.retired }
        .collect { "${it.to_source_name}|${it.to_concept_code}".toString() }.toSet()
def droppedMappings = selected.mappings.findAll { mapping ->
    mapping.map_type in ['CONCEPT-SET', 'Q-AND-A'] && !mapping.retired &&
            mapping.to_concept_url && !conceptUrls.contains(mapping.to_concept_url) &&
            !sameAsTargets.contains("${mapping.to_source_name}|${mapping.to_concept_code}".toString())
}
if (droppedMappings.size() != 9) {
    throw new IllegalStateException("Unexpected concept links to absent concepts: " +
            droppedMappings.collect { "${it.url} -> ${it.to_concept_url}" })
}
droppedMappings.each { it.drop_reason = 'target concept absent' }
// The importer uses a concept link's external_id as the stored link's UUID, so
// one without it cannot be saved. DemoQueueConcepts v4 repeats its Service ->
// Clinical Consultation link without one beside the original that carries it;
// only such an identity-less duplicate of a present link is dropped.
def linkKey = { "${it.map_type}|${it.from_concept_url}|${it.to_concept_url}".toString() }
Set identifiedLinks = selected.mappings.findAll {
    it.map_type in ['CONCEPT-SET', 'Q-AND-A'] && !it.retired && it.external_id
}.collect { linkKey(it) }.toSet()
def identityless = selected.mappings.findAll {
    it.map_type in ['CONCEPT-SET', 'Q-AND-A'] && !it.retired && !it.external_id && !droppedMappings.any { d -> d.is(it) }
}
def undroppable = identityless.findAll { !identifiedLinks.contains(linkKey(it)) }
if (!undroppable.isEmpty() || identityless.size() != 1) {
    throw new IllegalStateException("Concept links without external_id: " +
            identityless.collect { "${it.url} duplicate=${identifiedLinks.contains(linkKey(it))}" })
}
identityless.each { it.drop_reason = 'duplicate of an identified link'; droppedMappings << it }
Set droppedMappingUrls = droppedMappings.collect { it.url }.toSet()
selected.mappings = selected.mappings.findAll { !droppedMappingUrls.contains(it.url) }

def export = [
        type       : 'SRX OCL Composite',
        id         : 'srx-ocl-bundle',
        url        : '/srx/ocl/bundles/golden/',
        version    : '1',
        released   : true,
        concepts   : selected.concepts,
        mappings   : selected.mappings
]
byte[] exportBytes = canonicalJson(export)

File bundle = new File(inputRoot, 'srx-ocl-bundle.zip')
def crc = new CRC32()
crc.update(exportBytes)
bundle.withOutputStream { output ->
    def zip = new ZipOutputStream(output)
    try {
        def entry = new ZipEntry('export.json')
        entry.time = 0L
        entry.method = ZipEntry.STORED
        entry.size = exportBytes.length
        entry.compressedSize = exportBytes.length
        entry.crc = crc.value
        zip.putNextEntry(entry)
        zip.write(exportBytes)
        zip.closeEntry()
    } finally {
        zip.close()
    }
}

def manifest = [
        schema_version: 1,
        artifact      : 'srx-ocl-bundle.zip',
        selection     : [identity: 'url',
                         freshness: ['version_updated_on', 'version_created_on', 'updated_on'],
                         serialization_tiebreaker: 'archive_exported_at'],
        inputs        : inputs.sort { it.path },
        counts        : [input_archives: archives.size(), concepts: selected.concepts.size(),
                         mappings: selected.mappings.size(), items: selected.concepts.size() + selected.mappings.size(),
                         collision_urls: collisions.size()],
        name_normalizations: nameNormalizations.sort { it.url },
        dropped_mappings: droppedMappings.collect {
            [url: it.url, map_type: it.map_type, from_concept_url: it.from_concept_url,
             to_concept_url: it.to_concept_url, reason: it.drop_reason]
        }.sort { it.url },
        collisions    : collisions.sort { left, right ->
            (left.type <=> right.type) ?: (left.url <=> right.url)
        },
        bundle_sha256 : sha256(bundle.bytes)
]
new File(inputRoot, 'srx-ocl-bundle-manifest.json').bytes = canonicalJson(manifest)

archives.each { archive ->
    if (!archive.delete()) {
        throw new IllegalStateException("Unable to remove staged OCL source archive: ${archive}")
    }
}

log.info(("Built deterministic SRX OCL bundle from ${archives.size()} archives: " +
        "${selected.concepts.size()} concepts, ${selected.mappings.size()} mappings, " +
        "${collisions.size()} collision URLs, ${nameNormalizations.size()} name normalizations, " +
        "${droppedMappings.size()} dropped concept links").toString())
