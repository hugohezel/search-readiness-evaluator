Enter the identifiers into the [Search Readiness Evaluator](https://search-readiness-evaluator.dyn.cloud.e-infra.cz/) one at a time. For each check, **Mapped fields** lists the metadata fields it uses. Click a field to highlight its value in the adjacent **Raw response** panel.

Mark one box per check with an X to record your own assessment, and use **Note** for any comment on that check.

## General review and MD-A00405

- I looked through what each field does across multiple deposits.

### G1.1

**Check:** Does at least one dataset identifier have a known namespace and match the syntax for that namespace?

#### General

**Note:** The check is useful in principle, but it is partly self-referencing and will therefore pass by construction. Consider excluding `internalId` and `local` from scoring.

#### MD-A00405

**Note:** The check is useful in principle, but it is partly self-referencing and will therefore pass by construction. Consider excluding `internalId` and `local` from scoring.

### G1.2

**Check:** Does a record identifier match the requested dataset and version level, directly or through a documented alias?

#### General

**Note:** Could you clarify whether this only checks that all identifiers are identical? As with G1.1, it appears partly self-referencing: at least one identifier must match for the record to be discoverable in the first place.

#### MD-A00405

**Note:** Could you clarify whether this only checks that all identifiers are identical? As with G1.1, it appears partly self-referencing: at least one identifier must match for the record to be discoverable in the first place.

### G2.1

**Check:** Is there a nonblank title that contains more than a placeholder?

#### General

**Note:** This is a useful basic check. It may be worth noting that repositories usually enforce a non-empty title already.

#### MD-A00405

**Note:** This check works well here.

### G2.2

**Check:** Does a title identify the subject, data form, scale, place, time or origin of the data?

#### General

**Note:** Promising, but the results were inconsistent: it identified “entity” in one record and “subject” in another, and missed `data_form`. For `zenodo:18407255`, it also matched an irrelevant keyword.

#### MD-A00405

### G3.1

**Check:** Does any description identify what the dataset contains?

#### General

**Note:** This currently fails across the records I tested. One exception is `zenodo:17203643`, which was matched correctly.

#### MD-A00405

**Note:** This passes correctly here. More broadly, the check fails in most records I tested;

### G3.2

**Check:** Does a description give a fact about the data beyond what any title says?

#### General

**Note:** For `zenodo:15801561`, “used for testing” was accepted although it does not add meaningful information about the data. The system prompt could be stricter to avoid overly generous matches.

#### MD-A00405

**Note:** The check works as expected here.

### G4.1

**Check:** Is there at least one searchable keyword, subject label or indexable subject code?

#### General

**Note:** For `MD-A00405`, the subject term `G1` is unclear. For `zenodo:15801561`, `POPC` is a useful keyword in the title, but `"metadata.keywords[]": not supplied`. The check seems limited to explicitly supplied keywords; consider also recognizing searchable terms in titles and descriptions.

#### MD-A00405

**Note:** The returned terms are `G1`, `G2`, and `G3`; their meaning and relevance to searchability are unclear.

### G4.2

**Check:** Can every subject term be assessed against the title or description without a clear topical mismatch?

#### General

**Note:** This generally works well. Its main limitation is that it does not connect evidence across different parts of the text. In [zenodo:1051276](https://zenodo.org/records/1051276):

**Subject term:** `"metadata.keywords[5]": "реверсивная голографическая запись"`

**Title:** `"metadata.title": "Реверсивная поляризационная голографичес…"`

**Description:** `"metadata.description": "<p>Исследован процесс поляризационной го…"`

**Finding:** “There was no verifiable text evidence for this item.” However, supporting evidence appears at the beginning (which describes the method) and at the end of the paragraph (which states that the laser erases it).

#### MD-A00405

**Note:** **Subject term:** `"metadata.DOMAINS[6]": "Disordered"`

**Title:** `"metadata.NAME": "Coarse-grained simulation of TOC-P compl…"`

**Description:** `"metadata.DESCRIPTION": "Martini 2.2 Coarse-grained simulation of…"`

**LLM reasoning:** “AlphaFold predictions often include disordered regions. The context of structural prediction supports the presence of disordered domains without evidence of mismatch.”

**Supporting evidence:** “TOC-P structures were generated from AF3 predictions” (`metadata.DESCRIPTION`).

This inference seems too speculative: using AF3 predictions does not itself establish that disordered domains are a subject of the dataset.

### G4.3

**Check:** Does every controlled subject identify an existing vocabulary concept and use a matching label?

#### General

**Note:** I have not yet found a repository entry where this applies. MDDBR does not seem to provide controlled subjects; in Zenodo, subjects and keywords overlap but are not cross-checked. Please clarify what “controlled” means and which vocabulary or list defines it.

#### MD-A00405

**Note:** As noted above, no controlled subjects appear to be supplied, so I cannot assess this check.

### G5.1

**Check:** Does the record identify a specific scientific kind of data?

#### General

**Note:** The check works, but it appears self-referencing and likely to pass by construction. Could you clarify what additional evidence it is intended to establish?

#### MD-A00405

### G5.2

**Check:** Does the record describe how the data are structured for analysis?

#### General

**Note:** The criterion is quite broad, so a more specific definition would help. For `MD-A00405`, the response identifies a trajectory and continues with a definition of that word; for `10.5281/zenodo.18467186`, a table of files. It is not clear what level of structural detail is expected.

#### MD-A00405

**Note:** **Title:** `"metadata.NAME": "Coarse-grained simulation of TOC-P compl…"`

**Description:** `"metadata.DESCRIPTION": "Martini 2.2 Coarse-grained simulation of…"`

**Representation:** `"metadata.TYPE": "trajectory"`

**LLM reasoning:** “The metadata explicitly describes the data organization as a ‘Time-ordered series of molecular coordinate frames’, which is an unambiguous structural description of the simulation trajectory format.”

**Supporting evidence:** “Time-ordered series of molecular coordinate frames” (`metadata.TYPE`).

Defining “trajectory” does not describe how the data are structured for analysis; more concrete file or analysis structure would be needed.

### G5.3

**Check:** Is the file list complete, with an identifiable format for every data file and at least one data file?

#### General

**Note:** For `MD-A00405`, JPG was identified, but the MD extensions TPR and XTC were not. Please also define what “complete” means and how completeness is checked.

#### MD-A00405

**Note:** The check does not yet recognize the relevant MD file types.

### G6.1

**Check:** Does the record name a creator, contributor or publisher?

#### General

**Note:** For `MD-A00405`:

**Actor name:** `"metadata.AUTHORS": "Astrid F Brandner, Syma Khalid"`

**Entry:** “The supplied entry has the wrong structure for this field.”

By contrast, for `zenodo:17203643`:

**Actor name:** `"metadata.creators[0].name": "JH"`

**Name:** “Present.”

The handling of structured and unstructured actor names could be made more consistent.

#### MD-A00405

**Note:** Authors are present, so this should pass.

### G6.2

**Check:** Does each listed person or organisation have a role as specific as the repository requires?

#### General

**Note:** For `zenodo:17203643`, the output states “The listed role is ‘JH’”, while also giving:

**Actor name:** `"metadata.creators[0].name": "JH"`

**Documented role:** Creator.

Also, `metadata.authors` and the description do not normally encode roles, so the expected evidence needs clarification.

#### MD-A00405

**Note:** An organisation is present, but I do not see role information. Please clarify how the repository-specific role requirement should be assessed from these fields.

### G6.3

**Check:** Is every supplied actor identifier valid, registered and linked to a person or organisation with a matching name?

#### General

**Note:** This works overall. I would nevertheless like clarification on the verification step. The output says:

**Syntax:** “Valid. Expected format `Four hyphenated groups of four characters with a valid ORCID check digit`.”

Could you confirm that ORCID syntax and the checksum are validated programmatically rather than inferred by an LLM?

#### MD-A00405

**Note:** This is not applicable here, so handling it as unassessable is appropriate.

### G6.4

**Check:** Does the record link a named institution to producing or publishing the dataset?

#### General

**Note:** For `MD-A00405`:

**Institution name:** `"metadata.GROUPS": "Computational Microbiology Group - Depar…"`

**Entry:** “The supplied entry has the wrong structure for this field.”

**Institution linked to producing or publishing the data:** “Confirmed.”

These findings seem inconsistent; please clarify how the entry structure affects the result.

#### MD-A00405

**Note:** An organisation is present, so this should pass.

### G6.5

**Check:** Is there a valid publication or update date?

#### General

**Note:** Could you clarify how this improves findability? Checking that the date is “in the format declared by the repository” seems self-referencing and likely always to be true.

#### MD-A00405

### G7.1

**Check:** Can readers tell what object or population was studied?

#### General

**Note:** This generally works well, but it can be overgenerous. For [zenodo:15002712](https://zenodo.org/records/15002712), it appears to infer an answer from weak evidence. Requiring more direct support would improve reliability.

#### MD-A00405

**Note:** The result is useful but incomplete because it does not list everything that was studied.

### G7.2

**Check:** Does at least one variable have a meaningful name and a link to the object or population it describes?

#### General

**Note:** I have not yet encountered an entry with a mapped field for this check. Neither `MD-A00405` nor `10.5281/zenodo.18467186` has one, but the former fails while the latter is marked “unsure”. More consistent handling would help.

#### MD-A00405

**Note:** Could you clarify the intended meaning of “variable”? The README does not explain it sufficiently for this context.

### G7.3

**Check:** Does a valid place or geometry identify where the data were collected or which area they represent?

#### General

**Note:** The same two examples show inconsistent outcomes: one fails with unnecessary evidence, while the other is marked “unsure”. Also, please clarify whether geolocation is intended to be in scope for this project.

#### MD-A00405

**Note:** The output states: “It does not contain any geographical place names, spatial coordinates, or geometric data representing a physical location or area where data were collected.” This absence is expected for an MD simulation, so geolocation seems out of scope here.

### G7.4

**Check:** Does a valid date or interval identify when observations or the represented events took place?

#### General

**Note:** The same two examples are problematic: the first fails, while the second maps the date of an arbitrary preprint **from its URL**. This criterion also seems outside the scope of MD.

#### MD-A00405

**Note:** The output states that the record “does not contain any information regarding the date or time when the observations or simulations occurred.” The record does include a publication date, although that is probably not the intended observation or simulation interval. This criterion appears out of scope for MD.

### G8.1

**Check:** Is at least one production method or instrument identified, with a role and scope for each?

#### General

**Note:** The evidence seems too permissive for [zenodo:15002712](https://zenodo.org/records/15002712):

**Description:** `"metadata.description": "<p>Modified LJ parameters on P and O ato…"`

**LLM reasoning:** “The description states that LJ parameters were ‘Modified’, which is a processing action applied to the specific scope of ‘LJ parameters on P and O atoms’.”

**Supporting evidence:** “Modified LJ parameters on P and O atoms.” (`metadata.description`)

Could you clarify what qualifies as a production method or instrument with a role and scope?

#### MD-A00405

**Note:** The result is reasonable, but I am not yet sure what evidence this check is intended to capture.

### G9.1

**Check:** Does at least one relationship name a specific target identifier or URI and explain its connection to the dataset?

#### General

**Note:** This is a good idea, but the inference still seems overgenerous and partly self-referencing. For [zenodo:15002712](https://zenodo.org/records/15002712):

**Relationship target:** `"metadata.relations.version[0].parent.pid_value": "15002711"`

**Related identifier:** “Present.”

**Relationship to this dataset:** “Confirmed.”

The output also uses `"doi": "10.5281/zenodo.15002712"` and `"metadata.doi": "10.5281/zenodo.15002712"`, then reasons: “The description explicitly states that the base force field for the dataset is ‘sage 2.2.0’. The subject is inferred as the dataset being described, and the target is the specific force field version.”

**Supporting evidence:** “Base FF is sage 2.2.0” (`metadata.description`). Stronger evidence for the inferred target and relationship would help.

^^ this reasoning just doesn't make sense

#### MD-A00405

**Note:** It is unclear why the relationship is confirmed. The output gives:

**Dataset identifiers:** `"accession": "MD-A00405"`, `"identifier": "MD-A00405"`, and `"internalId": "69b3e9ef6335462bac8046cc"`

**Description:** `"metadata.DESCRIPTION": "Martini 2.2 Coarse-grained simulation of…"` (plus two more fields)

**LLM reasoning:** “The description explicitly states that TOC-P structures were generated from predictions in the webserver, providing a clear relationship between the subject ‘TOC-P structures’ and the target URI ‘https://alphafoldserver.com’.”

**Supporting evidence:** “TOC-P structures were generated from AF3 predictions in the webserver (https://alphafoldserver.com)” (`metadata.DESCRIPTION`).

This establishes a mentioned generation method, but the intended relationship target and type still need clarification.

### G9.2

**Check:** Does each supplied target identifier have valid syntax and agree with its declared scheme?

#### General

**Note:** The goal is good, but the validation appears self-referencing: fields already enforced by the repository are checked against the repository's own field description. It would be more useful to validate identifiers against independent scheme requirements rather than only the mapped fields.

#### MD-A00405

**Note:** What counts as an identifier here? The check description says that it validates targets supplied by G9.1, but the inferred G9.1 targets do not appear to be available as declared identifiers with schemes. The dependency between these checks needs clarification.

### G9.3

**Check:** Does each declared relationship have a specific type and a clear direction, or a symmetric type?

#### General

**Note:** Please clarify what counts as a relationship target; the current term is too vague for me to assess the check.

#### MD-A00405

**Note:** **Relationship target, predicate, and description:** `"metadata.DESCRIPTION": "Martini 2.2 Coarse-grained simulation of…"`

**LLM reasoning:** “The dataset description states that the structures were ‘generated from’ predictions made in the specified webserver. This indicates that the dataset content is derived from the output of the target resource, mapping to the ‘isDerivedFrom’ relation with the dataset as the subject.”

**Relationship:** `isDerivedFrom`, from this dataset to the related object.

**Supporting evidence:** “TOC-P structures were generated from AF3 predictions in the webserver (https://alphafoldserver.com)” (`metadata.DESCRIPTION`).

Inferring `isDerivedFrom` from “generated from” is possible, but it seems speculative without explicit relationship metadata. Please clarify the intended evidence for this inference. Also, derived from does not sound like a good word here.

### G9.4

**Check:** Does every related identifier with a known resolver reach a destination specific to its target?

#### General

**Note:** For `10.5281/zenodo.18467186`, I would expect this DOI to resolve:

**Relationship target:** `"metadata.related_identifiers[0].identifier": "10.1101/2025.10.27.683105"`

**Relationship scheme:** `"metadata.related_identifiers[0].scheme": "doi"`

**Destination:** “Could not be verified.”

Could you clarify why verification failed? More generally, the meaning of “relationship target” remains unclear.

#### MD-A00405

**Note:** I cannot assess the intended behaviour from this output:

**Relationship target:** `"metadata.DESCRIPTION": "Martini 2.2 Coarse-grained simulation of…"`

**Destination:** “The returned page could not be identified as the target. HTTP 200. https://alphafoldserver.com”

What would qualify a destination as specific to its target when only a general service URL is available?

### Your feedback on this collection

Please write your answers in the boxes below.

**1. Are the mapped fields appropriate for each check?** For example, G8.1 uses `metadata.METHOD` and `metadata.PROGRAM` to assess how the data were produced. Do these fields in MDposit represent what G8.1 aims to verify? List any check whose fields do not fit, and say which fields you would use instead.

> **Your answer:**
>
> - **G1.1/G1.2:** `internalId`, `local`, and `node` are not appropriate mapped fields.
> - **G4:** Also consider `FF` and `ENSEMBLE`.
> - **G5:** Include `files`; for **G5.2**, use `files` and `analyses`.
> - **G6:** Consider `groups`, `contact`, `citation`, and `thanks`.
> - **G7:** Consider `domains`, `INPUT_LIGANDS`, `LIGANDS` (sequences are entities too), `FF`, and `syskeys`.
> - **G9:** Consider merging G9.1 and G9.3.

**2. Taken together, do the checks cover the criteria you would use to find a specific simulation in MDposit?** Name any search criteria that are missing.

> **Your answer:**
>
> The G9 checks would benefit from clearer definitions and stronger grounding in explicit metadata; currently, their inferred relationships are difficult to evaluate. Timestep, frame step (`framestep`), and temperature would also be useful search criteria.

**3. *(Optional)* Looking at the full Raw response, do you see any important fields that the checks overlook?** List the field names and why they matter.

> **Your answer:**
>
> Important overlooked fields include `groups`, `contact`, `version`, `license`, `citation`, `thanks`, `PDBIDS`, `references`, `ligands`, `wat`, and `analyses`, as well as the fields listed in question 1.
