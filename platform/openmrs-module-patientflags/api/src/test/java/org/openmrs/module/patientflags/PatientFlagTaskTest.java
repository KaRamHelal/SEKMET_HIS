package org.openmrs.module.patientflags;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Patient;
import org.openmrs.api.PatientService;
import org.openmrs.api.context.Context;
import org.openmrs.module.DaemonToken;
import org.openmrs.module.Module;
import org.openmrs.module.ModuleFactory;
import org.openmrs.module.patientflags.api.FlagService;
import org.openmrs.module.patientflags.task.PatientFlagTask;
import org.openmrs.test.BaseModuleContextSensitiveTest;

import java.lang.reflect.Method;
import java.util.List;

import static junit.framework.TestCase.assertFalse;
import static junit.framework.TestCase.assertTrue;

public class PatientFlagTaskTest extends BaseModuleContextSensitiveTest {

    protected static final String XML_DATASET_PATH = "org/openmrs/module/patientflags/include/";

    private static final String TEST_DATASET_FILE = XML_DATASET_PATH + "patientflagtest-dataset.xml";

    PatientFlagTask patientFlagTask;

    @Before
    public void initTestData() throws Exception {
        initializeInMemoryDatabase();
        executeDataSet(TEST_DATASET_FILE);
        patientFlagTask = new PatientFlagTask();
        PatientFlagTask.setDaemonToken(new DaemonToken("daemon token"));

        authenticate();

        Module flagModule = new Module("flag module");
        flagModule.setModuleId("flag module");
        flagModule.setModuleActivator(new PatientFlagsModuleActivator());

        Method passDaemonTokenMethod = ModuleFactory.class.getDeclaredMethod("passDaemonToken", Module.class);
        passDaemonTokenMethod.setAccessible(true);
        passDaemonTokenMethod.invoke(null, flagModule);

        Method getDaemonTokenMethod = ModuleFactory.class.getDeclaredMethod("getDaemonToken", Module.class);
        getDaemonTokenMethod.setAccessible(true);
        DaemonToken token = (DaemonToken)getDaemonTokenMethod.invoke(null, flagModule);

        PatientFlagTask.setDaemonToken(token);
    }
 
    @Test
    public void generatePatientFlags_shouldGeneratePatientFlagsForPatient() {
        Patient patient = Context.getService(PatientService.class).getPatient(1003);
        patientFlagTask.generatePatientFlags(patient);
        List<PatientFlag> patientFlags = Context.getService(FlagService.class).getPatientFlags(patient);
        assertFalse(patientFlags.isEmpty());
    }

    @Test
    public void generatePatientFlags_shouldGeneratePatientFlagsForFlag() {
        Patient patient = Context.getService(PatientService.class).getPatient(1003);
        Flag flag = Context.getService(FlagService.class).getFlag(1);
        patientFlagTask.generatePatientFlags(flag);
        List<PatientFlag> patientFlags = Context.getService(FlagService.class).getPatientFlags(patient);
        assertFalse(patientFlags.isEmpty());
    }

    // Patient 2 matches flag 1 (a drug allergy) and staff switched that flag off for them (voided row).
    @Test
    public void generatePatientFlags_shouldKeepAFlagSwitchedOffWhenTheFlagIsReevaluated() {
        Flag flag = Context.getService(FlagService.class).getFlag(1);
        PatientFlagTask.setDaemonToken(null); // record the flag without starting the daemon, then run in this thread
        patientFlagTask.generatePatientFlags(flag);
        patientFlagTask.run();
        assertTrue(activeFlags(2, flag).isEmpty());
    }

    @Test
    public void generatePatientFlags_shouldKeepAFlagSwitchedOffWhenThePatientIsReevaluated() {
        Patient patient = Context.getService(PatientService.class).getPatient(2);
        PatientFlagTask.setDaemonToken(null);
        patientFlagTask.generatePatientFlags(patient);
        patientFlagTask.run();
        assertTrue(activeFlags(2, Context.getService(FlagService.class).getFlag(1)).isEmpty());
    }

    private List<PatientFlag> activeFlags(int patientId, Flag flag) {
        Patient patient = Context.getService(PatientService.class).getPatient(patientId);
        return Context.getService(FlagService.class).getPatientFlags(patient).stream()
                .filter(patientFlag -> !patientFlag.getVoided() && flag.equals(patientFlag.getFlag()))
                .collect(java.util.stream.Collectors.toList());
    }

    @Test
    public void evaluateAllFlags_shouldEvaluateAllFlagsAndAllPatients() {
        Patient patient = Context.getService(PatientService.class).getPatient(1003);
        patientFlagTask.run();
        List<PatientFlag> patientFlags = Context.getService(FlagService.class).getPatientFlags(patient);
        assertFalse(patientFlags.isEmpty());
    }
}
