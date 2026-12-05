<#macro content>
  <span id="sekmet-demo-login-config" hidden
        data-host="${properties.demoLoginHost!}"
        data-username="${properties.demoLoginUsername!}"
        data-password="${properties.demoLoginPassword!}"></span>
  <#if properties.poweredByLogos?has_content>
    <p class="sekmet-powered-by-text">${msg("poweredBy")}</p>
    <div class="sekmet-powered-by-logos">
      <#list properties.poweredByLogos?split(',') as logo>
        <#assign logoFile = logo?trim?split(':')[0]>
        <#assign logoAlt = (logo?trim?split(':')[1])!''>
        <div class="sekmet-powered-by-logo">
          <img src="${url.resourcesPath}/img/${logoFile}" alt="${logoAlt}"/>
        </div>
      </#list>
    </div>
  </#if>
  <a href="/legal_sources">${msg("legalSources")}</a>
</#macro>
