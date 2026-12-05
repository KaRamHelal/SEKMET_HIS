import React, { Fragment, type ReactNode } from 'react';
import type { BedLayout } from '../types';
import styles from './ward-view.scss';

type RoomBed = {
  bedLayout: BedLayout;
  content: ReactNode;
};

type RoomGroup = {
  key: string;
  room?: BedLayout['room'];
  beds: ReactNode[];
};

const RoomBedGroups = ({ beds }: { beds: RoomBed[] }) => {
  const groups: RoomGroup[] = [];
  const rooms = new Map<string, RoomGroup>();

  beds.forEach(({ bedLayout, content }) => {
    if (!bedLayout.room) {
      groups.push({ key: `bed-${bedLayout.bedUuid}`, beds: [content] });
      return;
    }

    let group = rooms.get(bedLayout.room.uuid);
    if (!group) {
      group = { key: `room-${bedLayout.room.uuid}`, room: bedLayout.room, beds: [] };
      rooms.set(bedLayout.room.uuid, group);
      groups.push(group);
    }
    group.beds.push(content);
  });

  return (
    <>
      {groups.map((group) =>
        group.room ? (
          <section className={styles.roomGroup} key={group.key} aria-labelledby={`${group.key}-heading`}>
            <h3 className={styles.roomHeading} id={`${group.key}-heading`}>
              {group.room.display}
            </h3>
            {group.beds}
          </section>
        ) : (
          <Fragment key={group.key}>{group.beds}</Fragment>
        ),
      )}
    </>
  );
};

export default RoomBedGroups;
