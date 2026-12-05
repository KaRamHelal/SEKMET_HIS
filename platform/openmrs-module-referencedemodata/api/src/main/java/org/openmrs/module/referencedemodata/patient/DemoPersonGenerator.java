/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.patient;

import java.time.LocalDate;

import org.openmrs.Person;
import org.openmrs.PersonAddress;
import org.openmrs.PersonAttribute;
import org.openmrs.PersonAttributeType;
import org.openmrs.PersonName;
import org.openmrs.api.APIException;
import org.openmrs.api.context.Context;

import static org.openmrs.module.referencedemodata.ReferenceDemoDataUtils.toDate;

public class DemoPersonGenerator {

	public enum Journey { OUTPATIENT, INPATIENT, DIALYSIS, LONGITUDINAL }

	public static final class Profile {
		public final String givenName, middleName, familyName, gender, governorate, district, street, phone, wardUuid, reason, diagnosisUuid;
		public final String clinicalHistory;
		public final LocalDate birthdate;
		public final Journey journey;
		public final int parentIndex;

		private Profile(String row, int index) {
			String[] fields = row.split("\\|", -1);
			if (fields.length != 13) {
				throw new APIException("Egyptian V2 profile has an invalid field count");
			}
			givenName = fields[0];
			middleName = fields[1];
			familyName = fields[2];
			gender = fields[3];
			birthdate = "NEWBORN".equals(fields[4]) ? LocalDate.now().minusDays(1) : LocalDate.parse(fields[4]);
			governorate = fields[5];
			district = fields[6];
			street = fields[7];
			phone = fields[8];
			journey = Journey.valueOf(fields[9]);
			wardUuid = fields[10];
			parentIndex = Integer.parseInt(fields[11]);
			reason = fields[12];
			diagnosisUuid = DIAGNOSES[index];
			clinicalHistory = HISTORIES[index];
		}
	}
	
	private static final String MEDICINE = "bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac";
	private static final String SURGERY = "b962c31a-a961-480f-a476-ceff228fa17d";
	private static final String ICU = "ff91c17c-9371-4019-ba77-0e1f7c1f956d";
	private static final String PEDIATRICS = "2edb38e5-0572-48bc-a9d8-8dfc9a8447cc";
	private static final String OBSTETRICS = "5e6433f6-f75e-41cc-96a7-70f5e431c46b";
	private static final String NURSERY = "6ac0b415-8241-41e3-9c1e-bbd82f053174";

	// given | father and grandfather | family | sex | DOB | governorate |
	// district | street | phone | journey | ward | parent cohort index | reason
	private static final String[] CASES = {
			"محمد|أحمد عبد الرحمن|حسن|M|1980-05-14|القاهرة|قسم أول القاهرة الجديدة|عمارة 12، شارع التسعين|01123456789|OUTPATIENT||-1|متابعة ضغط الدم",
			"فاطمة|محمود علي|السيد|F|1977-08-22|الجيزة|قسم الدقي|عمارة 7، شارع التحرير|01012345678|OUTPATIENT||-1|متابعة السكري",
			"عمر|خالد أحمد|منصور|M|1994-11-02|القاهرة|قسم مصر الجديدة|عمارة 18، شارع الميرغني|01234567890|OUTPATIENT||-1|فحص دوري",
			"مريم|يوسف إبراهيم|خليل|F|1992-04-17|القليوبية|قسم بنها|عمارة 5، شارع فريد ندا|01523456789|OUTPATIENT||-1|استشارة طب الأسرة",
			"أحمد|علي مصطفى|الشافعي|M|1960-06-03|القاهرة|قسم المعادي|عمارة 9، شارع النصر|01123456780|OUTPATIENT||-1|متابعة آلام المفاصل",
			"سارة|نبيل حسن|مراد|F|1987-10-12|الجيزة|قسم العجوزة|عمارة 3، شارع جامعة الدول|01012345670|OUTPATIENT||-1|متابعة حمل",
			"آية|محمد عبد الحميد|حمدي|F|1990-07-09|القاهرة|قسم ثان القاهرة الجديدة|عمارة 21، شارع التسعين|01234567891|OUTPATIENT||-1|استشارة نساء وتوليد",
			"محمود|سامح عبد الله|زكي|M|1998-12-05|الجيزة|قسم الشيخ زايد|عمارة 6، شارع الشباب|01123456781|OUTPATIENT||-1|تأهيل حركي بعد كسر عظمة الفخذ",
			"ريم|أشرف حسام|هلال|F|1984-02-27|القاهرة|قسم أول مدينة نصر|عمارة 14، شارع عباس العقاد|01012345671|OUTPATIENT||-1|متابعة علاج طبيعي",
			"يوسف|محمد أحمد|حسن|M|2015-09-21|القاهرة|قسم أول القاهرة الجديدة|عمارة 12، شارع التسعين||OUTPATIENT||0|متابعة أطفال",
			"ليلى|عمر خالد|منصور|F|2019-01-08|القاهرة|قسم مصر الجديدة|عمارة 18، شارع الميرغني||OUTPATIENT||2|استشارة أطفال",
			"سلمى|أحمد مصطفى|خليل|F|2012-03-15|القليوبية|قسم بنها|عمارة 5، شارع فريد ندا||OUTPATIENT||3|متابعة أطفال",
			"عبد الله|حسين محمد|عادل|M|1957-05-07|القاهرة|قسم المعادي|عمارة 4، شارع 9|01123456782|INPATIENT|" + MEDICINE + "|-1|رعاية باطنية داخلية",
			"خالد|إبراهيم محمود|صالح|M|1985-06-18|الجيزة|قسم الأهرام|عمارة 10، شارع فيصل|01012345672|INPATIENT|" + SURGERY + "|-1|متابعة جراحة وعظام",
			"فؤاد|عبد العزيز حسن|حمدي|M|1949-12-10|القاهرة|قسم روض الفرج|عمارة 2، شارع شبرا|01234567892|INPATIENT|" + ICU + "|-1|رعاية مركزة للبالغين",
			"ياسين|محمود علي|السيد|M|2017-05-30|الجيزة|قسم الدقي|عمارة 7، شارع التحرير||INPATIENT|" + PEDIATRICS + "|1|متابعة أطفال داخلية",
			"نور|عادل عبد المنعم|فاروق|F|1996-08-11|القاهرة|قسم أول القاهرة الجديدة|عمارة 16، شارع التسعين|01123456783|INPATIENT|" + OBSTETRICS + "|-1|رعاية ما بعد الولادة",
			"علي|أحمد محمود|فاروق|M|NEWBORN|القاهرة|قسم أول القاهرة الجديدة|عمارة 16، شارع التسعين||INPATIENT|" + NURSERY + "|16|ملاحظة مولود حديث",
			"إبراهيم|حسن عبد الحميد|مرسي|M|1972-01-19|الجيزة|قسم أول 6 أكتوبر|عمارة 8، الحي السابع|01012345673|DIALYSIS|024b99ef-194d-4a56-9e25-a8eda5fb8397|-1|جلسة غسيل كلوي مجدولة",
			"هبة|محمود سعيد|نصر|F|1968-04-26|القليوبية|قسم أول شبرا الخيمة|عمارة 11، شارع ترعة الإسماعيلية|01123456784|DIALYSIS|36e67538-d351-46a9-b801-0247bfeaabd8|-1|متابعة غسيل كلوي",
			"طارق|عبد الحميد يوسف|عثمان|M|1965-09-04|القاهرة|قسم الزيتون|عمارة 13، شارع طومان باي|01234567893|LONGITUDINAL||-1|متابعة مرض مزمن",
			"منى|أحمد سالم|النجار|F|1981-11-24|الجيزة|قسم الجيزة|عمارة 19، شارع مراد|01012345674|LONGITUDINAL||-1|متابعة دورية",
			"كريم|محمود عبد الوهاب|زهران|M|2009-02-16|القاهرة|قسم النزهة|عمارة 23، شارع جسر السويس|01123456785|LONGITUDINAL||-1|متابعة مراهق",
			"دينا|مصطفى أحمد|شريف|F|1988-07-13|الجيزة|قسم العجوزة|عمارة 25، شارع السودان|01523456780|LONGITUDINAL||-1|متابعة تأهيل بعد تثبيت كسر عظمة الفخذ",
			"رنا|يوسف علي|عبد الرحمن|F|1993-03-11|القاهرة|قسم أول مدينة نصر|عمارة 30، شارع مصطفى النحاس|01234567894|LONGITUDINAL||-1|متابعة نساء وتوليد"
	};

	// Existing OpenMRS Diagnosis concepts; a healthy check and healthy newborn
	// have no invented diagnosis. Every other entry matches its case narrative.
	private static final String[] DIAGNOSES = {
			"117399AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "119481AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			null, "106AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"114702AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "132678AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"132678AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "114931AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"114702AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "106AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"10AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "121375AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"117399AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "114931AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"149537AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "121375AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			null, null,
			"120577AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "120577AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"117399AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "119481AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"121375AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "114931AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
			"132678AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
	};

	// Case-specific chart history, including the medication information available
	// at registration. A native prescription is created only by a clinical order.
	private static final String[] HISTORIES = {
		"ارتفاع ضغط معروف منذ عدة سنوات؛ يتناول علاج الضغط المعتاد ويحتاج مراجعة العبوات والجرعات في الزيارة.",
		"سكري نمط ثانٍ في المتابعة؛ تتناول علاج السكري المعتاد وتراجع سجل قياس السكر مع الفريق.",
		"لا مرض مزمن معروف أو علاج يومي مبلغ عنه؛ يحضر للفحص الوقائي.",
		"أعراض رشح وسيلان أنف حديثة؛ لا مرض مزمن أو علاج يومي مبلغ عنه.",
		"آلام مفاصل مزمنة تحد الحركة أحياناً؛ يراجع الأدوية المسكنة مع الطبيب قبل تغييرها.",
		"حمل قائم في متابعة العيادة؛ تؤكد أدوية الحمل والمكملات مع فريق النساء والولادة.",
		"متابعة نساء وتوليد دورية؛ لا أعراض إسعافية أو علاج يومي مبلغ عنه.",
		"يتابع التأهيل بعد كسر عظمة الفخذ؛ يراجع المسكنات وخطة التحميل مع الفريق.",
		"تتابع العلاج الطبيعي بسبب ألم مفاصل متكرر؛ تراجع استخدام المسكنات مع المعالج.",
		"طفل يرافقه والده بسبب رشح حديث؛ لا مرض مزمن أو دواء يومي مبلغ عنه.",
		"طفلة ترافقها والدتها بسبب سعال والتهاب شعب حاد؛ لا علاج يومي مبلغ عنه.",
		"طفلة مصابة بالربو ترافقها الأسرة؛ تراجع بخاخات العلاج وخطة الأعراض مع الفريق.",
		"ارتفاع ضغط معروف مع حاجة إلى مراقبة داخلية؛ تستكمل مراجعة الأدوية المنزلية عند الدخول.",
		"كسر عظمة الفخذ قيد تقييم الجراحة؛ توثق الأدوية السابقة قبل أي تدخل.",
		"حالة تنفسية حادة تحت مراقبة الرعاية المركزة؛ تعتمد الأدوية أثناء الإقامة على أوامر الفريق المعالج.",
		"طفل مصاب بالربو يحتاج مراقبة سريرية في جناح الأطفال؛ تراجع البخاخات مع ولي الأمر.",
		"أم في رعاية ما بعد الولادة؛ تراجع أدوية الحمل والرضاعة مع فريق النساء والولادة.",
		"مولود حديث من الأم المسجلة في جناح الولادة؛ لا تاريخ دوائي مستقل.",
		"مرض كلوي مزمن مع غسيل دوري؛ تراجع قائمة الأدوية وقياسات ما قبل الجلسة مع الوحدة.",
		"مرض كلوي مزمن في برنامج غسيل دوري؛ تراجع أدوية المنزل وقياسات الجلسة مع الوحدة.",
		"ارتفاع ضغط في متابعة طويلة؛ يراجع انتظام العلاج المنزلي وقراءات الضغط.",
		"سكري في متابعة دورية؛ تراجع الأدوية المنزلية وقراءات السكر في كل زيارة.",
		"مراهق مصاب بالربو في متابعة مع ولي الأمر؛ تراجع البخاخات وخطة النوبات.",
		"تتابع بعد تثبيت كسر عظمة الفخذ؛ تراجع المسكنات وموضع الإجراء مع الطبيب.",
		"متابعة نساء وتوليد متكررة؛ تراجع العلاجات الحالية وأي أعراض جديدة عند الزيارة."
	};

	private static final Profile[] PROFILES = new Profile[CASES.length];

	static {
		if (CASES.length != 25 || DIAGNOSES.length != CASES.length || HISTORIES.length != CASES.length) {
			throw new IllegalStateException("Egyptian V2 profile count differs from the approved cohort");
		}
		for (int i = 0; i < CASES.length; i++) {
			PROFILES[i] = new Profile(CASES[i], i);
		}
	}

	public static int profileCount() {
		return PROFILES.length;
	}

	public static Profile profile(int index) {
		if (index < 0 || index >= PROFILES.length) {
			throw new APIException("Egyptian V2 has no patient profile at index " + index);
		}
		return PROFILES[index];
	}
	
	public static Person populatePerson(Person person, Profile profile) {
		PersonName personName = new PersonName();
		personName.setGivenName(profile.givenName);
		personName.setMiddleName(profile.middleName);
		personName.setFamilyName(profile.familyName);
		person.addName(personName);

		PersonAddress patientAddress = new PersonAddress();
		patientAddress.setAddress1(profile.street);
		patientAddress.setCityVillage(profile.district);
		patientAddress.setCountyDistrict(profile.district);
		patientAddress.setStateProvince(profile.governorate);
		patientAddress.setCountry("مصر");
		person.addAddress(patientAddress);

		person.setBirthdate(toDate(profile.birthdate));
		person.setBirthdateEstimated(false);
		person.setGender(profile.gender);

		String contact = profile.phone;
		if (contact.isEmpty() && profile.parentIndex >= 0) {
			contact = profile(profile.parentIndex).phone;
		}
		if (!contact.isEmpty()) {
			PersonAttributeType type = Context.getPersonService()
					.getPersonAttributeTypeByUuid("14d4f066-15f5-102d-96e4-000c29c2a5d7");
			if (type == null || type.getRetired()) {
				throw new APIException("Native Telephone Number attribute type is unavailable");
			}
			PersonAttribute attribute = new PersonAttribute();
			attribute.setAttributeType(type);
			attribute.setValue(contact);
			person.addAttribute(attribute);
		}
		return person;
	}
	
}
