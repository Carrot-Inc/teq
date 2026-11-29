use super::*;
use crate::tir::SuperCall;

impl Worker<'_> {
    pub(in crate::typer) fn imported_super_member(&self, sym: SymId) -> Option<(Name, Option<u32>)> {
        self.loaded.as_ref()?.super_members.get(&sym).copied()
    }

    pub(super) fn import_super_accessors(&mut self, tr: ClassId, file: u32, members: &[Entry]) {
        for e in members {
            let Some(&decl) = self.file_tables(file).terms.get(&e.addr) else { continue };
            let Some((name, getter)) = self.imported_super_member(decl) else { continue };
            if let Some(member) = self.super_accessor_denotation(tr, decl, name, getter) {
                self.note_mixin_super_call(tr, SuperCall { member, getter });
            }
        }
    }

    // SuperAccessors.scala 65-77 takes the symbol selected on super (TypeAssigner.scala 264-267).
    // Scala2Unpickler.scala 664-668 compares its alternatives' infos as seen from the accessor's owner.
    fn super_accessor_denotation(&mut self, tr: ClassId, decl: SymId, name: Name, getter: Option<u32>) -> Option<SymId> {
        let parents = self.syms.class(tr).parents.iter().copied().reduce(|a, b| self.types.inter(a, b))?;
        let (entry, _) = self.find_inherited_member(parents, name)?;
        let alternatives = self.syms.alternatives(entry).map_or_else(|| vec![entry], |a| a.to_vec());
        let acc = self.super_member_info(decl, tr, tr);
        let mut found = None;
        for m in alternatives {
            let mut member = self.super_member_info(m, tr, tr);
            if let Some(i) = getter {
                if self.default_declarer(m, i as usize).is_none() {
                    continue;
                }
                let mut before = 0;
                let Some(clause) = member.clauses.iter().position(|cl| {
                    before += cl.params.len();
                    before > i as usize
                }) else { continue };
                member.clauses.truncate(clause);
            }
            if self.matching_method_infos(&member, &acc, Vec::new(), true) {
                if found.is_some() {
                    return None;
                }
                found = Some(m);
            }
        }
        found
    }
}
