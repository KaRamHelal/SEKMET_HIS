<p align="center">
    <a href="https://docs.ozone-his.com/"><img src="https://raw.githubusercontent.com/ozone-his/.github/refs/heads/main/profile/ozone-logo.png" alt="Ozone" width="30%"/></a>
</p>

<h3 align="center">The Instant HIS</h3>

<p align="center">
    Welcome to Ozone's open-source repositories!
    <br/>Engage with the Ozone community and access useful resources below:
</p>

<h3 align="center">
    <a href="https://docs.ozone-his.com/">Docs</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://talk.openmrs.org/c/software/ozone-his/70">Forum</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://openmrs.slack.com/archives/C02PYQD5D0A">Chat Room</a>
</h3>

## SEKMET laboratory boundary

This repository keeps Ozone's single `eip-openmrs-senaite` application-pair
boundary. OpenMRS owns signed ServiceRequests, Tasks, exact-order Observations
and one DiagnosticReport; SENAITE owns admitted specimen custody, analysis,
verification, publication and source returned documents.

The boundary admits internal laboratory work and external send-outs with local
specimen collection. A direct external referral creates no SENAITE request or
Task. Current SENAITE state is converged idempotently: publication,
republication and retraction update the same report; the final existing
OpenMRS Provider may become performer; unresolved performer correlation stays
visible on the Task; and one typed send-out document is copied byte-for-byte
through the native OpenMRS Attachments route with exact order lineage.

Modified SENAITE requests are replayed from the pair's durable state directory.
The cursor advances by complete timestamp groups only. Network, authentication
and owner availability failures retain the cursor; contradictory identity,
duplicate reports/tasks/documents, physical document loss and other bounded
per-item poison fail the affected Task without suppressing later items.
