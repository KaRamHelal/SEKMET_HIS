/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.mapper.odoo;

import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CountryHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CountryStateHandler;
import com.ozonehis.eip.odoo.openmrs.mapper.ToOdooMapping;
import com.ozonehis.eip.odoo.openmrs.model.Partner;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import lombok.Setter;
import org.hl7.fhir.r4.model.Address;
import org.hl7.fhir.r4.model.ContactPoint;
import org.hl7.fhir.r4.model.Element;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.StringType;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Setter
@Component
public class PartnerMapper implements ToOdooMapping<Patient, Partner> {

    private static final String ADDRESS_EXTENSION_URL = "http://fhir.openmrs.org/ext/address";

    private static final String ADDRESS1_EXTENSION = "http://fhir.openmrs.org/ext/address#address1";

    private static final String ADDRESS2_EXTENSION = "http://fhir.openmrs.org/ext/address#address2";

    @Autowired
    private CountryHandler countryHandler;

    @Autowired
    private CountryStateHandler countryStateHandler;

    @Override
    public Partner toOdoo(Patient patient) {
        if (patient == null) {
            return null;
        }
        Partner partner = new Partner();
        partner.setOpenmrsPatientUuid(patient.getIdPart());
        partner.setPartnerActive(patient.getActive());
        String patientName = getPatientName(patient).orElse("");
        String patientIdentifier = getPreferredPatientIdentifier(patient).orElse("");
        partner.setHospitalPatientIdentifier(patientIdentifier);
        partner.setPartnerName(patientName);
        patient.getTelecom().stream()
                .filter(contact -> contact.getSystem() == ContactPoint.ContactPointSystem.PHONE)
                .map(ContactPoint::getValue)
                .filter(value -> value != null && !value.isBlank())
                .findFirst()
                .ifPresent(partner::setPartnerPhone);

        addAddress(patient, partner);
        return partner;
    }

    protected Optional<String> getPreferredPatientIdentifier(Patient patient) {
        return patient.getIdentifier().stream()
                .filter(identifier -> identifier.getUse() == Identifier.IdentifierUse.OFFICIAL)
                .findFirst()
                .map(Identifier::getValue);
    }

    protected Optional<String> getPatientName(Patient patient) {
        return patient.getName().stream()
                .findFirst()
                .map(name -> Stream.concat(
                                name.getGiven().stream().map(StringType::getValue),
                                Stream.of(name.getFamily()))
                        .filter(part -> part != null && !part.isBlank())
                        .map(String::trim)
                        .collect(Collectors.joining(" ")));
    }

    protected void addAddress(Patient patient, Partner partner) {
        if (patient.hasAddress()) {
            Address fhirAddress = patient.getAddress().stream()
                    .filter(address -> address.getUse() == Address.AddressUse.HOME)
                    .findFirst()
                    .orElse(patient.getAddressFirstRep());
            partner.setPartnerCity(fhirAddress.getCity());
            Integer countryId = countryHandler.getCountryId(fhirAddress.getCountry());
            partner.setPartnerCountryId(countryId);
            partner.setPartnerZip(fhirAddress.getPostalCode());
            partner.setPartnerStateId(countryStateHandler.getStateId(fhirAddress.getState(), countryId));
            if (fhirAddress.getType() != null) {
                partner.setPartnerType(fhirAddress.getType().getDisplay());
            }

            if (fhirAddress.hasExtension()) {
                List<Extension> extensions = fhirAddress.getExtension();
                List<Extension> addressExtensions = extensions.stream()
                        .filter(extension -> extension.getUrl().equals(ADDRESS_EXTENSION_URL))
                        .findFirst()
                        .map(Element::getExtension)
                        .orElse(new ArrayList<>());

                addressExtensions.stream()
                        .filter(extension -> extension.getUrl().equals(ADDRESS1_EXTENSION))
                        .findFirst()
                        .ifPresent(extension -> partner.setPartnerStreet(
                                extension.getValue().toString()));

                addressExtensions.stream()
                        .filter(extension -> extension.getUrl().equals(ADDRESS2_EXTENSION))
                        .findFirst()
                        .ifPresent(extension -> partner.setPartnerStreet2(
                                extension.getValue().toString()));
            }
        }
    }
}
