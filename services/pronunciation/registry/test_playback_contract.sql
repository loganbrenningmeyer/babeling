-- Run in a disposable database after migrations 016 through 022.
BEGIN;
SET LOCAL plpgsql.check_asserts=on;
DO $test$
DECLARE
 a bytea:=sha256('a'); b bytea:=sha256('b'); c bytea:=sha256('c');
 d bytea:=sha256('d'); e bytea:=sha256('e'); f bytea:=sha256('f');
 other_cut bigint; direct_id bigint; cut_id bigint; seq_id bigint; pieces_id bigint; word_id bigint;
BEGIN
 INSERT INTO audio_reader_unit VALUES
 (a,'ed','build','book','pt',1,b,0,1,'sentence',0,3,d),
 (b,'ed','build','book','pt',1,b,0,2,'sentence',3,6,d),
 (c,'ed','build','book','pt',1,b,0,NULL,'paragraph',0,6,e),
 (d,'ed','build','book','pt',1,b,0,1,'word',0,1,f);
 INSERT INTO audio_request VALUES (a,'pt','Ana','sentence','Boa noite.','{}'),
 (b,'pt','Ana','passage','Boa noite. Boa noite.','{}'),(c,'pt','Ana','word','Boa','{}');
 INSERT INTO audio_take SELECT lookup_sha,d,e,1,voice,lang,kind,20 FROM audio_request;
 INSERT INTO audio_source SELECT e,'test',row_number() over(order by kind),1,lookup_sha,d,
 requested_text,1000,24000,1,'test',null FROM audio_request;
 INSERT INTO audio_take_status SELECT lookup_sha,d,'valid','test','{}' FROM audio_request;
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (e,a,'Ana','direct',1,'verified','{}') RETURNING plan_id INTO direct_id;
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (e,c,'Ana','sequence',0,'verified','{}') RETURNING plan_id INTO seq_id;
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method)
 SELECT direct_id,0,a,e,'test',source_job,d,0,1000,'unnecessary','whole' FROM audio_source WHERE lookup_sha=a;
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=direct_id);
 ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=seq_id);
 INSERT INTO audio_derivative VALUES(direct_id,e,f,'objects/abc',24000,900,'[[0,900,0,100,1000]]');
 ASSERT (SELECT alignment_state='pending' FROM audio_playback_assets WHERE plan_id=direct_id);
 INSERT INTO audio_highlights VALUES(direct_id,e,f,'unavailable',null,'{}');
 ASSERT (SELECT alignment_state='unavailable' FROM audio_playback_assets WHERE plan_id=direct_id);
 BEGIN
   INSERT INTO audio_highlights VALUES(direct_id,e,a,'mfa','[[0,90]]','{}');
   RAISE EXCEPTION 'unrelated timing accepted';
 EXCEPTION WHEN foreign_key_violation THEN NULL;
 END;
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (e,b,'Ana','extract',1,'verified','{}') RETURNING plan_id INTO cut_id;
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method,boundary_version,alignment_source,word_lo,word_hi,token_map)
 SELECT cut_id,0,b,e,'test',source_job,d,500,1000,'verified','midpoint','v1','mfa',2,4,'[[3,5,2,4]]'
 FROM audio_source WHERE lookup_sha=b;
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=seq_id);
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (b,a,'Ana','extract',1,'verified','{}') RETURNING plan_id INTO other_cut;
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method,boundary_version,alignment_source,word_lo,word_hi,token_map)
 SELECT other_cut,0,b,e,'test',source_job,d,0,500,'verified','midpoint','v1','mfa',0,2,'[[0,2,0,2]]'
 FROM audio_source WHERE lookup_sha=b;
 UPDATE audio_playback_part SET extraction='failed' WHERE plan_id=cut_id;
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=direct_id);
 ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=seq_id);
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=other_cut);
 UPDATE audio_playback_part SET extraction='verified',end_sample=1001 WHERE plan_id=cut_id;
 ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=cut_id);
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (f,a,'Ana','pieces',2,'verified','{}') RETURNING plan_id INTO pieces_id;
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method,pause_ms)
 SELECT pieces_id,0,a,e,'test',source_job,d,0,1000,'unnecessary','whole',160 FROM audio_source WHERE lookup_sha=a;
 ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=pieces_id);
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method)
 SELECT pieces_id,1,a,e,'test',source_job,d,0,1000,'unnecessary','whole' FROM audio_source WHERE lookup_sha=a;
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=pieces_id);
 UPDATE audio_playback_plan SET voice='Wrong' WHERE plan_id=pieces_id;
 ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=pieces_id);
 INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
 VALUES (e,d,'Ana','direct',1,'verified','{}') RETURNING plan_id INTO word_id;
 INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
 start_sample,end_sample,extraction,boundary_method)
 SELECT word_id,0,c,e,'test',source_job,d,0,1000,'unnecessary','whole' FROM audio_source WHERE lookup_sha=c;
 ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=word_id);
 -- Migration 022: a punctuation-only sentence is skipped, never played.
 DECLARE g bytea:=sha256('g'); h bytea:=sha256('h'); said bigint; quiet bigint; par bigint;
 BEGIN
  INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
  VALUES (g,a,'Ana','direct',1,'verified','{}') RETURNING plan_id INTO said;
  INSERT INTO audio_playback_part(plan_id,ordinal,lookup_sha,edition_sha,campaign,source_job,master_sha,
  start_sample,end_sample,extraction,boundary_method)
  SELECT said,0,a,e,'test',source_job,d,0,1000,'unnecessary','whole' FROM audio_source WHERE lookup_sha=a;
  INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
  VALUES (g,c,'Ana','sequence',0,'verified','{}') RETURNING plan_id INTO par;
  ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=par);
  INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
  VALUES (g,b,'Ana','silent',0,'verified','{}') RETURNING plan_id INTO quiet;
  ASSERT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=par);
  ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=quiet);
  -- A paragraph of silence alone has nothing to play.
  INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
  VALUES (h,a,'Ana','silent',0,'verified','{}'),(h,b,'Ana','silent',0,'verified','{}');
  INSERT INTO audio_playback_plan(batch_sha,unit_sha,voice,mode,expected_parts,association,provenance)
  VALUES (h,c,'Ana','sequence',0,'verified','{}') RETURNING plan_id INTO par;
  ASSERT NOT (SELECT audio_ready FROM audio_playback_readiness WHERE plan_id=par);
 END;
 UPDATE audio_take_status SET validity='failed' WHERE lookup_sha=a;
 ASSERT NOT EXISTS (SELECT 1 FROM audio_playback_assets WHERE plan_id=direct_id);
END $test$;
ROLLBACK;
