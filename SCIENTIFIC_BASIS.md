# Scientific basis — design notes, not validation

Future implementation will use explicit coordinate frames, epoch, time scale
and units. Store UTC timestamps and distinguish frame exposure from host
arrival. A calibrated lens projection and orientation are required to convert
pixel positions into sight lines; atmospheric refraction and timing error must
be modeled or explicitly excluded.

For candidate tracks represented by unit vectors u and v, the normal of the
great circle is proportional to u cross v. A proposed radiant r has angular
distance asin(abs(n dot r)) for normalized n. Degenerate or uncertain short
tracks must not yield definitive assignments. Direction, activity period,
radiant drift and measurement uncertainty are additional constraints.
Angular motion alone does not establish physical velocity.

Future algorithms must be validated against independent references and real
observations. No coordinate computation or shower classifier is included in M0.
