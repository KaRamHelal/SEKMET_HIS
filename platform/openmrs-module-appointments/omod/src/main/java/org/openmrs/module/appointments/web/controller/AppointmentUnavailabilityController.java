package org.openmrs.module.appointments.web.controller;

import org.openmrs.api.APIException;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;
import org.openmrs.module.appointments.service.AppointmentUnavailabilityService;
import org.openmrs.module.appointments.web.contract.AppointmentUnavailabilityRequest;
import org.openmrs.module.appointments.web.mapper.AppointmentUnavailabilityMapper;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseBody;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@Controller
@RequestMapping("/rest/" + RestConstants.VERSION_1 + "/appointmentUnavailability")
public class AppointmentUnavailabilityController extends BaseRestController {

    @Autowired
    private AppointmentUnavailabilityService appointmentUnavailabilityService;

    @Autowired
    private AppointmentUnavailabilityMapper appointmentUnavailabilityMapper;

    @RequestMapping(method = RequestMethod.POST)
    @ResponseBody
    public ResponseEntity<Object> create(@RequestBody List<AppointmentUnavailabilityRequest> requests) {
        List<AppointmentUnavailability> values = appointmentUnavailabilityMapper.fromRequests(requests);
        return new ResponseEntity<>(appointmentUnavailabilityMapper.toResponses(
                appointmentUnavailabilityService.save(values)), HttpStatus.CREATED);
    }

    @RequestMapping(method = RequestMethod.GET)
    @ResponseBody
    public ResponseEntity<Object> getAll(
            @RequestParam(value = "locationUuid", required = false) String locationUuid,
            @RequestParam(value = "serviceUuid", required = false) String serviceUuid,
            @RequestParam(value = "providerUuid", required = false) String providerUuid,
            @RequestParam(value = "startDateTime", required = false) String startDateTime,
            @RequestParam(value = "endDateTime", required = false) String endDateTime,
            @RequestParam(value = "includeVoided", required = false, defaultValue = "false") boolean includeVoided,
            @RequestParam(value = "limit", required = false) Integer limit) {
        AppointmentUnavailabilitySearchParams params = appointmentUnavailabilityMapper.toSearchParams(
                locationUuid, serviceUuid, providerUuid, startDateTime, endDateTime, includeVoided, limit);
        return new ResponseEntity<>(appointmentUnavailabilityMapper.toResponses(
                appointmentUnavailabilityService.getAll(params)), HttpStatus.OK);
    }

    @RequestMapping(method = RequestMethod.GET, value = "/{uuid}")
    @ResponseBody
    public ResponseEntity<Object> getByUuid(@PathVariable("uuid") String uuid) {
        AppointmentUnavailability value = appointmentUnavailabilityService.getByUuid(uuid);
        if (value == null) {
            return new ResponseEntity<>(HttpStatus.NOT_FOUND);
        }
        return new ResponseEntity<>(appointmentUnavailabilityMapper.toResponse(value), HttpStatus.OK);
    }

    @RequestMapping(method = RequestMethod.DELETE, value = "/{uuid}")
    @ResponseBody
    public ResponseEntity<Object> voidByUuid(@PathVariable("uuid") String uuid,
            @RequestParam("voidReason") String voidReason) {
        AppointmentUnavailability value = appointmentUnavailabilityService.getByUuid(uuid);
        if (value == null) {
            return new ResponseEntity<>(HttpStatus.NOT_FOUND);
        }
        if (!value.getVoided()) {
            appointmentUnavailabilityService.voidAppointmentUnavailability(value, voidReason);
        }
        return new ResponseEntity<>(HttpStatus.NO_CONTENT);
    }

    @ExceptionHandler(APIException.class)
    public ResponseEntity<Object> handleApiException(APIException exception) {
        Map<String, Object> error = new HashMap<>();
        error.put("message", exception.getMessage());
        return new ResponseEntity<>(error, HttpStatus.BAD_REQUEST);
    }
}
