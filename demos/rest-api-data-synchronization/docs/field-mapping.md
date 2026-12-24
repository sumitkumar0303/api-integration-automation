# Customer Field Mapping

| Source field | Destination field | Required rule / transformation |
| --- | --- | --- |
| customer_id | external_id | String, trim; 1–64 characters; case-sensitive opaque identifier with letters/digits/hyphen/underscore. Never changed by PATCH. |
| name | display_name | String; trim; 1–120 characters. |
| email | email_address | String; trim; 1–254 characters; simple email shape validation. Preserve local-part case; lowercase the domain only. |
| status | is_active | String; trim and lowercase; active → true, inactive → false; reject other values. |
| (target generated) | id | Target internal identifier; never supplied by source. |

This demonstration requires all four source fields. A missing/invalid field does not delete or overwrite a destination value; the entire record is deferred. Actual production email validation, null-handling, status taxonomy and ownership rules must be agreed with the business.

When a destination record exists, compare only mapped fields, and PATCH only fields that differ. Extra source attributes are ignored. No delete operation is included. The schemas describe illustrative input structure; preprocessing and individual validation impose additional business rules documented here.
