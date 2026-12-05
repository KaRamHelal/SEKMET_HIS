package org.openmrs.module.appointments.dao.impl;

import org.apache.commons.lang.StringUtils;
import org.hibernate.Criteria;
import org.hibernate.Session;
import org.hibernate.SessionFactory;
import org.hibernate.criterion.Restrictions;
import org.openmrs.module.appointments.dao.AppointmentUnavailabilityDao;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;

import javax.persistence.TypedQuery;
import javax.persistence.criteria.CriteriaBuilder;
import javax.persistence.criteria.CriteriaQuery;
import javax.persistence.criteria.Predicate;
import javax.persistence.criteria.Root;
import java.util.ArrayList;
import java.util.List;

public class AppointmentUnavailabilityDaoImpl implements AppointmentUnavailabilityDao {

    private SessionFactory sessionFactory;

    public void setSessionFactory(SessionFactory sessionFactory) {
        this.sessionFactory = sessionFactory;
    }

    @Override
    public AppointmentUnavailability save(AppointmentUnavailability unavailability) {
        sessionFactory.getCurrentSession().saveOrUpdate(unavailability);
        return unavailability;
    }

    @Override
    public AppointmentUnavailability getByUuid(String uuid) {
        Session session = sessionFactory.getCurrentSession();
        Criteria criteria = session.createCriteria(AppointmentUnavailability.class);
        criteria.add(Restrictions.eq("uuid", uuid));
        AppointmentUnavailability result = (AppointmentUnavailability) criteria.uniqueResult();
        if (result != null) {
            session.evict(result);
        }
        return result;
    }

    @Override
    public List<AppointmentUnavailability> getAll(AppointmentUnavailabilitySearchParams searchParams) {
        CriteriaBuilder builder = sessionFactory.getCurrentSession().getCriteriaBuilder();
        CriteriaQuery<AppointmentUnavailability> criteria = builder.createQuery(AppointmentUnavailability.class);
        Root<AppointmentUnavailability> root = criteria.from(AppointmentUnavailability.class);
        List<Predicate> predicates = new ArrayList<>();

        if (StringUtils.isNotBlank(searchParams.getLocationUuid())) {
            predicates.add(builder.equal(root.get("location").get("uuid"), searchParams.getLocationUuid()));
        }
        if (StringUtils.isNotBlank(searchParams.getServiceUuid())) {
            predicates.add(builder.equal(root.get("service").get("uuid"), searchParams.getServiceUuid()));
        }
        if (StringUtils.isNotBlank(searchParams.getProviderUuid())) {
            predicates.add(builder.equal(root.get("provider").get("uuid"), searchParams.getProviderUuid()));
        }
        if (searchParams.getStartDateTime() != null) {
            predicates.add(builder.greaterThan(root.get("endDateTime"), searchParams.getStartDateTime()));
        }
        if (searchParams.getEndDateTime() != null) {
            predicates.add(builder.lessThan(root.get("startDateTime"), searchParams.getEndDateTime()));
        }
        if (!searchParams.isIncludeVoided()) {
            predicates.add(builder.equal(root.get("voided"), false));
        }
        if (!predicates.isEmpty()) {
            criteria.where(builder.and(predicates.toArray(new Predicate[0])));
        }
        criteria.orderBy(builder.asc(root.get("startDateTime")));

        TypedQuery<AppointmentUnavailability> query = sessionFactory.getCurrentSession().createQuery(criteria);
        if (searchParams.getLimit() != null && searchParams.getLimit() > 0) {
            query.setMaxResults(searchParams.getLimit());
        }
        return query.getResultList();
    }
}
